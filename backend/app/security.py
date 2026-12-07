import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, Request, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import AuthSession, User

SESSION_COOKIE = "th_session"
_ph = PasswordHasher()


# ---------- passwords ----------
def hash_password(pw: str) -> str:
    return _ph.hash(pw)


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return _ph.verify(hashed, pw)
    except (VerifyMismatchError, InvalidHashError):
        return False


# ---------- sessions ----------
def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    days = get_settings().session_days
    db.add(AuthSession(token_hash=_hash_token(token), user_id=user.id,
                       expires_at=datetime.now(timezone.utc) + timedelta(days=days)))
    db.commit()
    return token


def delete_session(db: Session, token: str) -> None:
    s = db.scalar(select(AuthSession).where(AuthSession.token_hash == _hash_token(token)))
    if s:
        db.delete(s)
        db.commit()


def set_session_cookie(response, token: str) -> None:
    s = get_settings()
    response.set_cookie(SESSION_COOKIE, token, max_age=s.session_days * 86400, httponly=True,
                        secure=s.is_production, samesite="lax", path="/")


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    s = db.scalar(select(AuthSession).where(AuthSession.token_hash == _hash_token(token)))
    if not s or _aware(s.expires_at) < datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")
    user = db.get(User, s.user_id)
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account disabled")
    return user


# ---------- CSRF ----------
# The SPA sends X-Requested-With on every state-changing request. Browsers won't add custom
# headers to cross-site form posts, and CORS is closed, so this blocks CSRF together with SameSite=Lax.
async def csrf_protect(request: Request) -> None:
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        if request.headers.get("x-requested-with") != "TrainingHub":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing CSRF header")


# ---------- token encryption ----------
def _fernet() -> Fernet:
    key = get_settings().encryption_key
    if not key:
        # Derive a stable key from SECRET_KEY so development works without extra setup.
        key = base64.urlsafe_b64encode(hashlib.sha256(get_settings().secret_key.encode()).digest()).decode()
    return Fernet(key.encode())


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken as e:
        raise RuntimeError("Could not decrypt a stored token. Was ENCRYPTION_KEY changed?") from e


# ---------- signed OAuth state ----------
def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().secret_key, salt="oauth-state")


def sign_state(user_id: int, provider: str) -> str:
    return _serializer().dumps({"u": user_id, "p": provider, "n": secrets.token_hex(4)})


def read_state(state: str, max_age: int = 900) -> dict:
    try:
        return _serializer().loads(state, max_age=max_age)
    except (BadSignature, SignatureExpired) as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Sign-in link expired. Try connecting again.") from e
