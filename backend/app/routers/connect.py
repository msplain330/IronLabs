"""WHOOP/Strava connections, sync, weekly email, calendar feed and Sheet import."""
import secrets

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import jobs
from ..config import get_settings
from ..db import get_db
from ..importer import import_sheet
from ..integrations import strava, whoop
from ..integrations.common import IntegrationError, http_client, save_tokens
from ..models import Connection, Profile, User
from ..security import csrf_protect, current_user, read_state, sign_state

router = APIRouter(tags=["connections"])
PROVIDERS = {"whoop": whoop, "strava": strava}


def _enabled(provider: str) -> bool:
    s = get_settings()
    return s.whoop_enabled if provider == "whoop" else s.strava_enabled


def _provider(provider: str):
    if provider not in PROVIDERS:
        raise HTTPException(404, "Unknown provider")
    if not _enabled(provider):
        raise HTTPException(400, f"{provider.title()} isn't configured on this server yet (see README).")
    return PROVIDERS[provider]


@router.get("/api/integrations")
def status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = get_settings()
    conns = {c.provider: c for c in db.scalars(select(Connection).where(Connection.user_id == user.id))}
    p = db.get(Profile, user.id)
    out = {}
    for name in PROVIDERS:
        c = conns.get(name)
        out[name] = {"enabled": _enabled(name), "connected": bool(c),
                     "last_sync_at": c.last_sync_at.isoformat() if c and c.last_sync_at else None,
                     "last_error": c.last_error if c else ""}
    out["email"] = {"enabled": s.email_enabled, "weekly_email": p.weekly_email, "to": user.email}
    out["calendar_url"] = f"{s.base_url.rstrip('/')}/calendar/{p.calendar_token}.ics"
    return out


@router.get("/api/integrations/{provider}/connect")
def connect(provider: str, user: User = Depends(current_user)):
    mod = _provider(provider)
    return RedirectResponse(mod.authorize_url(sign_state(user.id, provider)), status_code=302)


@router.get("/api/integrations/{provider}/callback")
def callback(provider: str, request: Request, code: str = "", state: str = "", error: str = "",
             db: Session = Depends(get_db)):
    mod = _provider(provider)
    if error:
        return RedirectResponse(f"/settings?error={provider}-{error}", status_code=302)
    data = read_state(state)
    if data.get("p") != provider:
        raise HTTPException(400, "State mismatch")
    try:
        user = current_user(request, db)
    except HTTPException:
        return RedirectResponse("/login?next=/settings", status_code=302)
    if user.id != data.get("u"):
        raise HTTPException(400, "This sign-in link belongs to another account.")
    with http_client() as http:
        try:
            tok = mod.exchange_code(http, code)
        except IntegrationError as e:
            return RedirectResponse(f"/settings?error={provider}-token&detail={str(e)[:80]}", status_code=302)
    ext = str((tok.get("athlete") or {}).get("id", "")) if provider == "strava" else ""
    save_tokens(db, user.id, provider, tok, ext)
    try:
        jobs.sync_user(db, user.id)
    except Exception:  # first sync errors show in settings; the connection itself worked
        pass
    return RedirectResponse(f"/settings?connected={provider}", status_code=302)


@router.post("/api/integrations/{provider}/sync", dependencies=[Depends(csrf_protect)])
def sync_now(provider: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _provider(provider)
    return {"messages": jobs.sync_user(db, user.id)}


@router.post("/api/integrations/sync", dependencies=[Depends(csrf_protect)])
def sync_all_mine(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"messages": jobs.sync_user(db, user.id)}


@router.delete("/api/integrations/{provider}", dependencies=[Depends(csrf_protect)])
def disconnect(provider: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.scalar(select(Connection).where(Connection.user_id == user.id, Connection.provider == provider))
    if c:
        if provider == "strava":
            with http_client() as http:
                strava.revoke(c, http)
        db.delete(c)
        db.commit()
    return {"ok": True}


@router.post("/api/email/test", dependencies=[Depends(csrf_protect)])
def test_email(user: User = Depends(current_user), db: Session = Depends(get_db)):
    subject, html = jobs.weekly_email_html(db, user)
    try:
        jobs.send_email(user.email, subject, html)
    except Exception as e:
        raise HTTPException(400, f"Couldn't send: {e}") from e
    return {"ok": True, "subject": subject}


@router.get("/api/email/preview")
def preview_email(user: User = Depends(current_user), db: Session = Depends(get_db)):
    subject, html = jobs.weekly_email_html(db, user)
    return {"subject": subject, "html": html}


@router.post("/api/calendar/rotate", dependencies=[Depends(csrf_protect)])
def rotate_calendar(user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.get(Profile, user.id)
    p.calendar_token = secrets.token_urlsafe(24)
    db.commit()
    return {"calendar_url": f"{get_settings().base_url.rstrip('/')}/calendar/{p.calendar_token}.ics"}


@router.get("/calendar/{token}.ics")
def calendar_feed(token: str, db: Session = Depends(get_db)):
    p = db.scalar(select(Profile).where(Profile.calendar_token == token))
    if not p:
        raise HTTPException(404, "Not found")
    return Response(jobs.calendar_ics(db, p.user_id), media_type="text/calendar; charset=utf-8",
                    headers={"Cache-Control": "private, max-age=900"})


@router.post("/api/import/sheet", dependencies=[Depends(csrf_protect)])
async def import_google_sheet(file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    data = await file.read(10 * 1024 * 1024 + 1)
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(413, "File is larger than 10 MB.")
    if not data.startswith(b"PK"):
        raise HTTPException(400, "Upload the .xlsx file from Google Sheets (File > Download > Microsoft Excel).")
    try:
        return {"imported": import_sheet(db, user.id, data)}
    except Exception as e:
        db.rollback()
        raise HTTPException(400, f"Couldn't read that file: {e}") from e
