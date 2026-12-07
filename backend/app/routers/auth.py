from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import LoginAttempt, User
from ..schemas import LoginIn, PasswordChangeIn, RegisterIn
from ..security import (SESSION_COOKIE, create_session, csrf_protect, current_user, delete_session, hash_password,
                        set_session_cookie, verify_password)
from ..services import create_user

router = APIRouter(prefix="/api/auth", tags=["auth"], dependencies=[Depends(csrf_protect)])

MAX_FAILS, WINDOW_MIN = 5, 15


def _me(user: User) -> dict:
    return {"id": user.id, "email": user.email, "name": user.name}


@router.post("/register")
def register(body: RegisterIn, response: Response, db: Session = Depends(get_db)):
    if not get_settings().allow_signup:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Sign-ups are closed on this server.")
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with that email already exists.")
    user = create_user(db, body.email, body.password, body.name)
    set_session_cookie(response, create_session(db, user))
    return _me(user)


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email = body.email.lower()
    since = datetime.now(timezone.utc) - timedelta(minutes=WINDOW_MIN)
    fails = db.scalar(select(func.count()).select_from(LoginAttempt)
                      .where(LoginAttempt.email == email, LoginAttempt.success.is_(False), LoginAttempt.at >= since)) or 0
    if fails >= MAX_FAILS:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, f"Too many attempts. Try again in {WINDOW_MIN} minutes.")
    user = db.scalar(select(User).where(User.email == email))
    ok = bool(user and user.is_active and verify_password(body.password, user.password_hash))
    db.add(LoginAttempt(email=email, ip=request.client.host if request.client else "", success=ok))
    db.commit()
    if not ok:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password.")
    set_session_cookie(response, create_session(db, user))
    return _me(user)


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        delete_session(db, token)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return _me(user)


@router.post("/password")
def change_password(body: PasswordChangeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is wrong.")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    return {"ok": True}


@router.delete("/account")
def delete_account(response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(db.get(User, user.id))
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}
