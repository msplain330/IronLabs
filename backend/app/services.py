import secrets
from datetime import date

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .metrics import today_for
from .models import Activity, BikePart, PlannedSession, Profile, Shoe, User
from .plans import DEFAULT_BIKE_PARTS, build_plan
from .security import hash_password


def create_user(db: Session, email: str, password: str, name: str = "") -> User:
    user = User(email=email.lower().strip(), name=name.strip(), password_hash=hash_password(password))
    db.add(user)
    db.flush()
    db.add(Profile(user_id=user.id, calendar_token=secrets.token_urlsafe(24)))
    for component, replace_at, notes in DEFAULT_BIKE_PARTS:
        db.add(BikePart(user_id=user.id, component=component, replace_at=replace_at, notes=notes))
    db.commit()
    db.refresh(user)
    return user


def regenerate_plan(db: Session, profile: Profile) -> int:
    """Rebuild planned sessions from the race dates. Past days already in the plan are kept."""
    today = today_for(profile)
    uid = profile.user_id
    has_past = db.scalar(select(func.count()).select_from(PlannedSession)
                         .where(PlannedSession.user_id == uid, PlannedSession.date < today)) or 0
    days = build_plan(profile.marathon_date, profile.ironman_date)
    if has_past:
        db.execute(delete(PlannedSession).where(PlannedSession.user_id == uid, PlannedSession.date >= today))
        days = [d for d in days if d.date >= today]
    else:
        db.execute(delete(PlannedSession).where(PlannedSession.user_id == uid))
    db.add_all([PlannedSession(user_id=uid, date=d.date, plan=d.plan, week=d.week, phase=d.phase, session=d.session,
                               run_miles=d.run_miles, swim_yd=d.swim_yd, bike_min=d.bike_min, details=d.details,
                               strength=d.strength, focus=d.focus) for d in days])
    db.commit()
    return len(days)


def planned_on(db: Session, user_id: int, day: date) -> PlannedSession | None:
    return db.scalar(select(PlannedSession).where(PlannedSession.user_id == user_id, PlannedSession.date == day)
                     .order_by(PlannedSession.plan))


def active_plan(db: Session, user_id: int, today: date) -> str:
    """The plan today falls in; before any plan starts, the first one; after all, the last one."""
    p = planned_on(db, user_id, today)
    if p:
        return p.plan
    first = db.scalar(select(PlannedSession).where(PlannedSession.user_id == user_id, PlannedSession.date > today)
                      .order_by(PlannedSession.date))
    if first:
        return first.plan
    last = db.scalar(select(PlannedSession).where(PlannedSession.user_id == user_id).order_by(PlannedSession.date.desc()))
    return last.plan if last else "marathon"


def shoe_for_user(db: Session, user_id: int, shoe_id: int | None) -> Shoe | None:
    if not shoe_id:
        return None
    s = db.get(Shoe, shoe_id)
    return s if s and s.user_id == user_id else None


def duplicate_of(db: Session, user_id: int, day: date, sport: str, distance: float | None) -> Activity | None:
    rows = db.scalars(select(Activity).where(Activity.user_id == user_id, Activity.date == day, Activity.sport == sport)).all()
    for a in rows:
        if distance is None or a.distance_mi is None or abs(a.distance_mi - distance) < 0.01:
            return a
    return None
