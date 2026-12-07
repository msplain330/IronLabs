from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Connection
from ..security import decrypt, encrypt


class IntegrationError(Exception):
    pass


def redirect_uri(provider: str) -> str:
    return f"{get_settings().base_url.rstrip('/')}/api/integrations/{provider}/callback"


def http_client() -> httpx.Client:
    return httpx.Client(timeout=30)


def save_tokens(db: Session, user_id: int, provider: str, tok: dict, external_id: str = "") -> Connection:
    conn = db.scalar(select(Connection).where(Connection.user_id == user_id, Connection.provider == provider))
    if tok.get("expires_at"):
        expires = datetime.fromtimestamp(int(tok["expires_at"]), timezone.utc)
    else:
        expires = datetime.now(timezone.utc) + timedelta(seconds=int(tok.get("expires_in", 3600)))
    if not conn:
        conn = Connection(user_id=user_id, provider=provider, meta={})
        db.add(conn)
    conn.access_token = encrypt(tok["access_token"])
    if tok.get("refresh_token"):
        conn.refresh_token = encrypt(tok["refresh_token"])
    elif not conn.refresh_token:
        conn.refresh_token = encrypt("")
    conn.expires_at = expires
    if external_id:
        conn.external_id = external_id
    conn.last_error = ""
    db.commit()
    return conn


def post_token(http: httpx.Client, url: str, data: dict) -> dict:
    r = http.post(url, data=data)
    if r.status_code != 200:
        raise IntegrationError(f"Token request failed ({r.status_code}): {r.text[:200]}")
    return r.json()


def access_token(db: Session, conn: Connection, http: httpx.Client, token_url: str, refresh_extra: dict) -> str:
    exp = conn.expires_at if conn.expires_at.tzinfo else conn.expires_at.replace(tzinfo=timezone.utc)
    if exp - timedelta(minutes=2) > datetime.now(timezone.utc):
        return decrypt(conn.access_token)
    tok = post_token(http, token_url, {"grant_type": "refresh_token", "refresh_token": decrypt(conn.refresh_token), **refresh_extra})
    save_tokens(db, conn.user_id, conn.provider, tok)
    return tok["access_token"]
