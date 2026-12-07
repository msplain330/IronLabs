"""WHOOP developer API v2: recovery, sleep, cycles (strain) and workouts."""
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Activity, Connection, Profile, RecoveryDay
from .common import IntegrationError, access_token, post_token, redirect_uri

AUTH_URL = "https://api.prod.whoop.com/oauth/oauth2/auth"
TOKEN_URL = "https://api.prod.whoop.com/oauth/oauth2/token"
API = "https://api.prod.whoop.com/developer/v2"
SCOPES = "offline read:recovery read:sleep read:cycles read:workout"
FIRST_IMPORT_DAYS = 30


def authorize_url(state: str) -> str:
    s = get_settings()
    return AUTH_URL + "?" + urlencode({"client_id": s.whoop_client_id, "redirect_uri": redirect_uri("whoop"),
                                       "response_type": "code", "scope": SCOPES, "state": state})


def exchange_code(http: httpx.Client, code: str) -> dict:
    s = get_settings()
    return post_token(http, TOKEN_URL, {"grant_type": "authorization_code", "code": code, "client_id": s.whoop_client_id,
                                        "client_secret": s.whoop_client_secret, "redirect_uri": redirect_uri("whoop")})


def _token(db: Session, conn: Connection, http: httpx.Client) -> str:
    s = get_settings()
    return access_token(db, conn, http, TOKEN_URL, {"client_id": s.whoop_client_id, "client_secret": s.whoop_client_secret,
                                                     "scope": "offline"})


def _collection(http: httpx.Client, token: str, path: str, start: str) -> list[dict]:
    out, next_token = [], None
    for _ in range(60):
        params = {"limit": 25, "start": start}
        if next_token:
            params["nextToken"] = next_token
        r = http.get(API + path, params=params, headers={"Authorization": f"Bearer {token}"})
        if r.status_code != 200:
            raise IntegrationError(f"WHOOP {path} {r.status_code}: {r.text[:150]}")
        j = r.json()
        out += j.get("records", [])
        next_token = j.get("next_token")
        if not next_token:
            break
    return out


def _local_date(iso: str, tz: ZoneInfo) -> date:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(tz).date()


def _r1(x):
    return round(float(x), 1) if x is not None else None


def sport_for(name: str) -> str:
    n = (name or "").lower()
    if "run" in n:
        return "Run"
    if any(k in n for k in ("cycl", "bik", "spin")):
        return "Bike"
    if "swim" in n:
        return "Swim"
    if any(k in n for k in ("weight", "strength", "functional", "powerlift", "crossfit")):
        return "Strength"
    if any(k in n for k in ("sleep", "nap", "meditat", "breath")):
        return "Other"
    return "Cross-train"


def sync(db: Session, conn: Connection, http: httpx.Client, strava_connected: bool) -> str:
    profile = db.get(Profile, conn.user_id)
    tz = ZoneInfo(profile.timezone)
    token = _token(db, conn, http)
    last = conn.last_sync_at
    start_dt = (last.replace(tzinfo=last.tzinfo or timezone.utc) - timedelta(days=3)) if last else \
        datetime.now(timezone.utc) - timedelta(days=FIRST_IMPORT_DAYS)
    start = start_dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")

    sleeps = {}
    for s in _collection(http, token, "/activity/sleep", start):
        if s.get("nap") or not s.get("score"):
            continue
        sc = s["score"]
        st, need = sc.get("stage_summary") or {}, sc.get("sleep_needed") or {}
        asleep = (st.get("total_in_bed_time_milli", 0) - st.get("total_awake_time_milli", 0) - st.get("total_no_data_time_milli", 0)) / 3.6e6
        need_h = sum(need.get(k, 0) or 0 for k in ("baseline_milli", "need_from_sleep_debt_milli",
                                                   "need_from_recent_strain_milli", "need_from_recent_nap_milli")) / 3.6e6
        sleeps[s["id"]] = {"date": _local_date(s["end"], tz), "perf": sc.get("sleep_performance_percentage"),
                           "asleep": round(asleep, 1), "need": round(need_h, 1), "resp": sc.get("respiratory_rate")}
    strain = {c["id"]: c["score"]["strain"] for c in _collection(http, token, "/cycle", start) if c.get("score")}

    days = 0
    for rec in _collection(http, token, "/recovery", start):
        if rec.get("score_state") != "SCORED" or not rec.get("score"):
            continue
        sc, s = rec["score"], sleeps.get(rec.get("sleep_id"))
        d = s["date"] if s else _local_date(rec["created_at"], tz)
        row = db.scalar(select(RecoveryDay).where(RecoveryDay.user_id == conn.user_id, RecoveryDay.date == d))
        if not row:
            row = RecoveryDay(user_id=conn.user_id, date=d)
            db.add(row)
        row.source = "whoop"
        row.recovery = sc.get("recovery_score")
        row.hrv = _r1(sc.get("hrv_rmssd_milli"))
        row.resting_hr = sc.get("resting_heart_rate")
        row.spo2 = _r1(sc.get("spo2_percentage"))
        row.skin_temp_c = _r1(sc.get("skin_temp_celsius"))
        if s:
            row.sleep_performance, row.sleep_hours, row.sleep_need_hours = s["perf"], s["asleep"], s["need"]
            row.respiratory_rate = _r1(s["resp"])
        if rec.get("cycle_id") in strain:
            row.strain = _r1(strain[rec["cycle_id"]])
        days += 1

    enriched = added = 0
    for w in _collection(http, token, "/activity/workout", start):
        if w.get("score_state") != "SCORED" or not w.get("score"):
            continue
        sc = w["score"]
        sport = sport_for(w.get("sport_name", ""))
        d = _local_date(w["start"], tz)
        dur = (datetime.fromisoformat(w["end"].replace("Z", "+00:00")) - datetime.fromisoformat(w["start"].replace("Z", "+00:00"))).total_seconds() / 60
        if db.scalar(select(Activity).where(Activity.user_id == conn.user_id, Activity.whoop_id == w["id"])):
            continue
        candidates = db.scalars(select(Activity).where(Activity.user_id == conn.user_id, Activity.date == d,
                                                       Activity.sport == sport, Activity.whoop_id.is_(None))).all()
        if candidates:
            best = min(candidates, key=lambda a: abs((a.duration_min or 999) - dur))
            best.whoop_id, best.whoop_strain = w["id"], _r1(sc.get("strain"))
            if best.avg_hr is None and sc.get("average_heart_rate"):
                best.avg_hr = round(sc["average_heart_rate"])
            enriched += 1
            continue
        if strava_connected or sport == "Other":
            continue
        db.add(Activity(user_id=conn.user_id, date=d, sport=sport, duration_min=round(dur, 1),
                        distance_mi=round(sc["distance_meter"] / 1609.344, 2) if sc.get("distance_meter") else None,
                        avg_hr=round(sc["average_heart_rate"]) if sc.get("average_heart_rate") else None,
                        whoop_strain=_r1(sc.get("strain")), notes=f"WHOOP: {w.get('sport_name', '')}",
                        source="whoop", source_id=w["id"], whoop_id=w["id"]))
        added += 1
    conn.last_sync_at = datetime.now(timezone.utc)
    conn.last_error = ""
    db.commit()
    return f"WHOOP: {days} recovery days, {enriched} workouts given strain" + (f", {added} new workouts" if added else "")
