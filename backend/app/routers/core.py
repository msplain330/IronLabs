"""Profile, dashboard, plan, weekly summary, progress and quick logging."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import metrics
from ..db import get_db
from ..models import Activity, PlannedSession, Profile, RecoveryDay, User
from ..plans import RUN_IN_DETAILS, STRENGTH, run_type_for
from ..schemas import PlannedRunIn, ProfileIn
from ..security import csrf_protect, current_user
from ..services import active_plan, duplicate_of, planned_on, regenerate_plan, shoe_for_user

router = APIRouter(prefix="/api", tags=["core"], dependencies=[Depends(csrf_protect)])


def _profile(db: Session, user: User) -> Profile:
    return db.get(Profile, user.id)


def profile_out(user: User, p: Profile) -> dict:
    d = metrics.row_dict(p)
    d.pop("calendar_token", None)
    return {**d, "name": user.name, "email": user.email, "paces": metrics.paces(p)}


@router.get("/profile")
def get_profile(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return profile_out(user, _profile(db, user))


@router.put("/profile")
def update_profile(body: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = _profile(db, user)
    data = body.model_dump(exclude_unset=True)
    if "name" in data:
        user.name = data.pop("name") or ""
    if "default_shoe_id" in data and data["default_shoe_id"] and not shoe_for_user(db, user.id, data["default_shoe_id"]):
        raise HTTPException(400, "Unknown shoe")
    dates_changed = any(k in data and data[k] != getattr(p, k) for k in ("marathon_date", "ironman_date", "timezone"))
    for k, v in data.items():
        setattr(p, k, v)
    db.commit()
    if dates_changed:
        regenerate_plan(db, p)
    return profile_out(user, p)


def _day_out(day: PlannedSession) -> dict:
    return metrics.row_dict(day)


@router.get("/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = _profile(db, user)
    today = metrics.today_for(p)
    plan = active_plan(db, user.id, today)
    weeks = metrics.weekly_summary(db, user.id, plan, today, metrics.paces(p)["mp_seconds"])
    this_week = next((w for w in weeks if w["current"]), None)
    upcoming = db.scalars(select(PlannedSession).where(PlannedSession.user_id == user.id, PlannedSession.date > today,
                                                       PlannedSession.date <= today + timedelta(days=7))
                          .order_by(PlannedSession.date)).all()
    first = db.scalar(select(PlannedSession).where(PlannedSession.user_id == user.id).order_by(PlannedSession.date))
    rec_rows = db.scalars(select(RecoveryDay).where(RecoveryDay.user_id == user.id,
                                                    RecoveryDay.date > today - timedelta(days=40))).all()
    rec = metrics.recovery_with_trends(rec_rows, today)
    rec_today = next((r for r in rec if r["date"] == today.isoformat()), None)
    recent = db.scalars(select(Activity).where(Activity.user_id == user.id)
                        .order_by(Activity.date.desc(), Activity.id.desc()).limit(6)).all()
    planned_today = planned_on(db, user.id, today)
    logged_today = db.scalars(select(Activity).where(Activity.user_id == user.id, Activity.date == today)).all()
    return {
        "today": today.isoformat(), "plan": plan,
        "today_session": _day_out(planned_today) if planned_today else None,
        "plan_starts": first.date.isoformat() if first and first.date > today else None,
        "logged_today": [metrics.row_dict(a) for a in logged_today],
        "recovery_today": rec_today,
        "baselines": metrics.baselines(rec_rows, today),
        "this_week": this_week,
        "upcoming": [_day_out(d) for d in upcoming],
        "recent": [metrics.row_dict(a) for a in recent],
        "days_to_marathon": (p.marathon_date - today).days if p.marathon_date and p.marathon_date >= today else None,
        "days_to_ironman": (p.ironman_date - today).days if p.ironman_date and p.ironman_date >= today else None,
        "paces": metrics.paces(p), "default_shoe_id": p.default_shoe_id,
        "next_strength_workout": p.next_strength_workout,
        "has_dates": bool(p.marathon_date or p.ironman_date),
    }


@router.get("/plan")
def get_plan(plan: str = Query("marathon", pattern="^(marathon|ironman)$"), user: User = Depends(current_user),
             db: Session = Depends(get_db)):
    p = _profile(db, user)
    today = metrics.today_for(p)
    days = db.scalars(select(PlannedSession).where(PlannedSession.user_id == user.id, PlannedSession.plan == plan)
                      .order_by(PlannedSession.date)).all()
    if not days:
        return {"days": [], "today": today.isoformat()}
    acts = db.scalars(select(Activity).where(Activity.user_id == user.id, Activity.date >= days[0].date,
                                             Activity.date <= days[-1].date)).all()
    by_day: dict = {}
    for a in acts:
        by_day.setdefault(a.date, []).append(a)
    out = []
    for d in days:
        logged = by_day.get(d.date, [])
        run_mi = sum(a.distance_mi or 0 for a in logged if a.sport == "Run")
        summary = ", ".join(a.sport + (f" {a.distance_mi:g} mi" if a.distance_mi else "") for a in logged)
        out.append({**_day_out(d), "logged_run_mi": round(run_mi, 2), "logged": summary,
                    "status": metrics.day_status(d, run_mi, today)})
    return {"days": out, "today": today.isoformat()}


@router.get("/weekly")
def weekly(plan: str = Query("marathon", pattern="^(marathon|ironman)$"), user: User = Depends(current_user),
           db: Session = Depends(get_db)):
    p = _profile(db, user)
    return metrics.weekly_summary(db, user.id, plan, metrics.today_for(p), metrics.paces(p)["mp_seconds"])


@router.get("/progress")
def progress(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return metrics.progress(db, user.id, metrics.today_for(_profile(db, user)))


@router.post("/log-planned-run")
def log_planned_run(body: PlannedRunIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = _profile(db, user)
    today = metrics.today_for(p)
    day = planned_on(db, user.id, today)
    if not day:
        raise HTTPException(400, "Today isn't within your plan dates. Log it as a normal session instead.")
    miles = day.run_miles
    if not miles:
        m = RUN_IN_DETAILS.search(day.details)
        miles = float(m.group(1)) if m else 0
    if not miles and not body.distance_mi:
        raise HTTPException(400, f"No run planned today ({day.session}).")
    shoe = shoe_for_user(db, user.id, body.shoe_id or p.default_shoe_id)
    dup = duplicate_of(db, user.id, today, "Run", None)
    a = Activity(user_id=user.id, date=today, sport="Run", workout_type=run_type_for(day.session, day.details),
                 distance_mi=body.distance_mi or miles, duration_min=body.duration_min, shoe_id=shoe.id if shoe else None,
                 rpe=body.rpe, avg_hr=body.avg_hr, legs=body.legs, notes=body.notes)
    db.add(a)
    db.commit()
    return {"activity": metrics.row_dict(a), "planned_miles": miles, "duplicate_warning": bool(dup)}


@router.get("/strength/template")
def strength_template(workout: str = Query(None, pattern="^(A|B)$"), user: User = Depends(current_user),
                      db: Session = Depends(get_db)):
    from ..models import StrengthSet
    p = _profile(db, user)
    w = workout or p.next_strength_workout or "A"
    out = []
    for name, sets, reps in STRENGTH[w]:
        last = db.scalar(select(StrengthSet).where(StrengthSet.user_id == user.id, StrengthSet.exercise == name,
                                                   StrengthSet.weight_lb.is_not(None))
                         .order_by(StrengthSet.date.desc(), StrengthSet.id.desc()))
        out.append({"exercise": name, "sets": sets, "reps": reps, "last_weight": last.weight_lb if last else None,
                    "last_date": last.date.isoformat() if last else None})
    return {"workout": w, "exercises": out, "all": {k: [e[0] for e in v] for k, v in STRENGTH.items()}}
