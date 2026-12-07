"""Strava API v3: activity import with shoe matching."""
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Activity, Connection, PlannedSession, Shoe
from ..plans import run_type_for
from ..security import decrypt
from .common import IntegrationError, access_token, post_token, redirect_uri

AUTH_URL = "https://www.strava.com/oauth/authorize"
TOKEN_URL = "https://www.strava.com/oauth/token"
# Strava moves its API host on Jan 4, 2027. Try in order and remember what works.
API_BASES = ["https://www.strava.com/api/v3", "https://api-v3.strava.com/api/v3", "https://api-v3.strava.com"]
REVOKE_URLS = ["https://www.strava.com/oauth/revoke", "https://www.strava.com/oauth/deauthorize"]
FIRST_IMPORT_DAYS = 30


def authorize_url(state: str) -> str:
    return AUTH_URL + "?" + urlencode({"client_id": get_settings().strava_client_id, "response_type": "code",
                                       "redirect_uri": redirect_uri("strava"), "approval_prompt": "auto",
                                       "scope": "read,activity:read_all,profile:read_all", "state": state})


def exchange_code(http: httpx.Client, code: str) -> dict:
    s = get_settings()
    return post_token(http, TOKEN_URL, {"client_id": s.strava_client_id, "client_secret": s.strava_client_secret,
                                        "code": code, "grant_type": "authorization_code"})


def _token(db: Session, conn: Connection, http: httpx.Client) -> str:
    s = get_settings()
    return access_token(db, conn, http, TOKEN_URL, {"client_id": s.strava_client_id, "client_secret": s.strava_client_secret})


def _get(db: Session, conn: Connection, http: httpx.Client, path: str, params: dict | None = None):
    token = _token(db, conn, http)
    saved = (conn.meta or {}).get("base")
    bases = [saved] + [b for b in API_BASES if b != saved] if saved else API_BASES
    last = ""
    for base in bases:
        try:
            r = http.get(base + path, params=params, headers={"Authorization": f"Bearer {token}"})
        except httpx.HTTPError as e:
            last = str(e)
            continue
        if r.status_code == 200:
            if base != saved:
                conn.meta = {**(conn.meta or {}), "base": base}
            return r.json()
        last = f"{r.status_code} {r.text[:150]}"
        if r.status_code in (401, 403, 429):
            break
    raise IntegrationError(f"Strava request failed: {last}")


def sport_for(t: str) -> str:
    if "Run" in t:
        return "Run"
    if any(k in t for k in ("Ride", "Velomobile", "Handcycle")):
        return "Bike"
    if "Swim" in t:
        return "Swim"
    if any(k in t for k in ("WeightTraining", "Crossfit", "HighIntensityIntervalTraining", "Workout")):
        return "Strength"
    return "Cross-train"


def _shoe_for_gear(db: Session, user_id: int, gear_id: str, gear_name: str) -> Shoe | None:
    shoes = db.scalars(select(Shoe).where(Shoe.user_id == user_id)).all()
    for s in shoes:
        if s.strava_gear_id == gear_id:
            return s
    g = (gear_name or "").strip().lower()
    for s in shoes:
        if g and (s.name.strip().lower() == g or (s.model or "").strip().lower() == g):
            s.strava_gear_id = gear_id
            return s
    return None


def sync(db: Session, conn: Connection, http: httpx.Client) -> str:
    meta = dict(conn.meta or {})
    after = int(meta.get("last_epoch") or (datetime.now(timezone.utc) - timedelta(days=FIRST_IMPORT_DAYS)).timestamp())
    acts: list[dict] = []
    for page in range(1, 11):
        batch = _get(db, conn, http, "/athlete/activities", {"after": after - 86400, "per_page": 100, "page": page})
        acts += batch
        if len(batch) < 100:
            break
    gear = dict(meta.get("gear") or {})
    added = updated = 0
    newest = after
    unknown: set[str] = set()
    for a in sorted(acts, key=lambda x: x["start_date"]):
        src = str(a.get("id_str") or a["id"])
        newest = max(newest, int(datetime.fromisoformat(a["start_date"].replace("Z", "+00:00")).timestamp()))
        if db.scalar(select(Activity).where(Activity.user_id == conn.user_id, Activity.source == "strava", Activity.source_id == src)):
            continue
        sport = sport_for(a.get("sport_type") or a.get("type", ""))
        d = date.fromisoformat((a.get("start_date_local") or a["start_date"])[:10])
        dist = round(a["distance"] / 1609.344, 2) if a.get("distance") else None
        shoe = None
        if a.get("gear_id") and sport == "Run":
            if a["gear_id"] not in gear:
                try:
                    g = _get(db, conn, http, f"/gear/{a['gear_id']}")
                    gear[a["gear_id"]] = g.get("name") or f"{g.get('brand_name', '')} {g.get('model_name', '')}".strip()
                except IntegrationError:
                    gear[a["gear_id"]] = ""
            shoe = _shoe_for_gear(db, conn.user_id, a["gear_id"], gear[a["gear_id"]])
            if not shoe and gear[a["gear_id"]]:
                unknown.add(gear[a["gear_id"]])
        wtype = ""
        if sport == "Run":
            if a.get("workout_type") == 1:
                wtype = "Race"
            elif a.get("workout_type") == 2:
                wtype = "Long"
            else:
                p = db.scalar(select(PlannedSession).where(PlannedSession.user_id == conn.user_id, PlannedSession.date == d,
                                                           PlannedSession.run_miles > 0))
                wtype = run_type_for(p.session, p.details) if p else ("Tempo" if a.get("workout_type") == 3 else "Easy")
        hr = round(a["average_heartrate"]) if a.get("average_heartrate") else None
        dur = round(a["moving_time"] / 60, 1) if a.get("moving_time") else None
        # Merge with a hand-entered row for the same day, sport and about the same distance.
        manual = db.scalars(select(Activity).where(Activity.user_id == conn.user_id, Activity.date == d, Activity.sport == sport,
                                                   Activity.source.in_(("manual", "import")), Activity.source_id.is_(None))).all()
        match = next((m for m in manual if dist is None or m.distance_mi is None or abs(m.distance_mi - dist) <= 0.25), None)
        if match:
            match.source, match.source_id = "strava", src
            match.duration_min = match.duration_min or dur
            match.workout_type = match.workout_type or wtype
            match.avg_hr = match.avg_hr or hr
            if shoe and not match.shoe_id:
                match.shoe_id = shoe.id
            updated += 1
            continue
        db.add(Activity(user_id=conn.user_id, date=d, sport=sport, workout_type=wtype,
                        distance_mi=None if sport == "Strength" else dist, duration_min=dur,
                        shoe_id=shoe.id if shoe else None, avg_hr=hr, notes=a.get("name", ""),
                        source="strava", source_id=src))
        added += 1
    meta.update({"gear": gear, "last_epoch": newest, "base": (conn.meta or {}).get("base", meta.get("base"))})
    conn.meta = meta
    conn.last_sync_at = datetime.now(timezone.utc)
    conn.last_error = ""
    db.commit()
    msg = f"Strava: {added} new, {updated} matched"
    if unknown:
        msg += f" (add these shoes so runs land on them: {', '.join(sorted(unknown))})"
    return msg


def revoke(conn: Connection, http: httpx.Client) -> None:
    try:
        token = decrypt(conn.access_token)
    except RuntimeError:
        return
    for url in REVOKE_URLS:
        try:
            r = http.post(url, data={"access_token": token})
            if r.status_code < 400:
                return
        except httpx.HTTPError:
            continue
