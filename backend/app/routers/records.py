"""CRUD for activities, strength, fueling, recovery, shoes and bike parts."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import metrics
from ..db import get_db
from ..models import Activity, BikePart, FuelingEntry, Profile, RecoveryDay, Shoe, StrengthSet, User
from ..schemas import (ActivityIn, BikePartIn, FuelingIn, RecoveryIn, ShoeIn, StrengthSessionIn)
from ..security import csrf_protect, current_user
from ..services import duplicate_of, shoe_for_user

router = APIRouter(prefix="/api", tags=["records"], dependencies=[Depends(csrf_protect)])


def _owned(db: Session, model, obj_id: int, user: User):
    obj = db.get(model, obj_id)
    if not obj or obj.user_id != user.id:
        raise HTTPException(404, "Not found")
    return obj


def _today(db: Session, user: User) -> date:
    return metrics.today_for(db.get(Profile, user.id))


# ---------------- activities ----------------
@router.get("/activities")
def list_activities(start: date | None = None, end: date | None = None, sport: str | None = None,
                    limit: int = Query(200, le=1000), offset: int = 0,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Activity).where(Activity.user_id == user.id)
    if start:
        q = q.where(Activity.date >= start)
    if end:
        q = q.where(Activity.date <= end)
    if sport:
        q = q.where(Activity.sport == sport)
    rows = db.scalars(q.order_by(Activity.date.desc(), Activity.id.desc()).limit(limit).offset(offset)).all()
    shoes = {s.id: s.name for s in db.scalars(select(Shoe).where(Shoe.user_id == user.id))}
    out = []
    for a in rows:
        d = metrics.row_dict(a)
        d["shoe_name"] = shoes.get(a.shoe_id, "")
        d["pace"] = metrics.fmt_pace(a.duration_min * 60 / a.distance_mi) if a.sport == "Run" and a.distance_mi and a.duration_min else ""
        out.append(d)
    return out


def _check_activity(db: Session, user: User, body: ActivityIn):
    if body.sport == "Run" and body.distance_mi is None:
        raise HTTPException(422, "Enter the distance in miles for runs.")
    if body.shoe_id and not shoe_for_user(db, user.id, body.shoe_id):
        raise HTTPException(400, "Unknown shoe")


@router.post("/activities")
def create_activity(body: ActivityIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _check_activity(db, user, body)
    dup = duplicate_of(db, user.id, body.date, body.sport, body.distance_mi)
    data = body.model_dump()
    if body.sport != "Run":
        data["shoe_id"] = None
    a = Activity(user_id=user.id, source="manual", **data)
    db.add(a)
    db.commit()
    return {**metrics.row_dict(a), "duplicate_warning": bool(dup)}


@router.put("/activities/{aid}")
def update_activity(aid: int, body: ActivityIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = _owned(db, Activity, aid, user)
    _check_activity(db, user, body)
    for k, v in body.model_dump().items():
        setattr(a, k, v)
    db.commit()
    return metrics.row_dict(a)


@router.delete("/activities/{aid}")
def delete_activity(aid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(_owned(db, Activity, aid, user))
    db.commit()
    return {"ok": True}


# ---------------- strength ----------------
@router.post("/strength")
def save_strength(body: StrengthSessionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    for e in body.exercises:
        db.add(StrengthSet(user_id=user.id, date=body.date, workout=body.workout, exercise=e.exercise,
                           weight_lb=e.weight_lb, sets=e.sets, reps=e.reps, notes=e.notes))
    db.add(Activity(user_id=user.id, date=body.date, sport="Strength", workout_type=f"Workout {body.workout}",
                    duration_min=body.duration_min, notes=f"{len(body.exercises)} exercises"))
    p = db.get(Profile, user.id)
    p.next_strength_workout = "B" if body.workout == "A" else "A"
    db.commit()
    return {"ok": True, "saved": len(body.exercises), "next_workout": p.next_strength_workout}


@router.get("/strength")
def strength_history(limit: int = Query(300, le=2000), user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(StrengthSet).where(StrengthSet.user_id == user.id)
                      .order_by(StrengthSet.date.desc(), StrengthSet.id).limit(limit)).all()
    return [metrics.row_dict(r) for r in rows]


@router.delete("/strength/{sid}")
def delete_strength(sid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(_owned(db, StrengthSet, sid, user))
    db.commit()
    return {"ok": True}


# ---------------- fueling ----------------
def _fuel_out(f: FuelingEntry) -> dict:
    d = metrics.row_dict(f)
    d["carbs_per_hour"] = round(f.carbs_g / (f.duration_min / 60)) if f.carbs_g and f.duration_min else None
    return d


@router.get("/fueling")
def list_fueling(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [_fuel_out(f) for f in db.scalars(select(FuelingEntry).where(FuelingEntry.user_id == user.id)
                                             .order_by(FuelingEntry.date.desc(), FuelingEntry.id.desc()))]


@router.post("/fueling")
def create_fueling(body: FuelingIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    f = FuelingEntry(user_id=user.id, **body.model_dump())
    db.add(f)
    db.commit()
    return _fuel_out(f)


@router.put("/fueling/{fid}")
def update_fueling(fid: int, body: FuelingIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    f = _owned(db, FuelingEntry, fid, user)
    for k, v in body.model_dump().items():
        setattr(f, k, v)
    db.commit()
    return _fuel_out(f)


@router.delete("/fueling/{fid}")
def delete_fueling(fid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(_owned(db, FuelingEntry, fid, user))
    db.commit()
    return {"ok": True}


# ---------------- recovery ----------------
@router.get("/recovery")
def list_recovery(days: int = Query(120, le=1000), user: User = Depends(current_user), db: Session = Depends(get_db)):
    today = _today(db, user)
    rows = db.scalars(select(RecoveryDay).where(RecoveryDay.user_id == user.id)).all()
    from datetime import timedelta
    data = [r for r in metrics.recovery_with_trends(rows, today) if r["date"] >= (today - timedelta(days=days)).isoformat()]
    return {"rows": list(reversed(data)), "baselines": metrics.baselines(rows, today)}


@router.put("/recovery")
def upsert_recovery(body: RecoveryIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = db.scalar(select(RecoveryDay).where(RecoveryDay.user_id == user.id, RecoveryDay.date == body.date))
    if not r:
        r = RecoveryDay(user_id=user.id, date=body.date, source="manual")
        db.add(r)
    for k, v in body.model_dump(exclude={"date"}).items():
        if v is not None:
            setattr(r, k, v)
    db.commit()
    return metrics.row_dict(r)


@router.delete("/recovery/{rid}")
def delete_recovery(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(_owned(db, RecoveryDay, rid, user))
    db.commit()
    return {"ok": True}


# ---------------- shoes ----------------
@router.get("/shoes")
def list_shoes(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return metrics.shoe_stats(db, user.id)


@router.post("/shoes")
def create_shoe(body: ShoeIn, make_default: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = Shoe(user_id=user.id, **body.model_dump())
    db.add(s)
    db.flush()
    if make_default:
        db.get(Profile, user.id).default_shoe_id = s.id
    db.commit()
    return metrics.row_dict(s)


@router.put("/shoes/{sid}")
def update_shoe(sid: int, body: ShoeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _owned(db, Shoe, sid, user)
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    db.commit()
    return metrics.row_dict(s)


@router.delete("/shoes/{sid}")
def delete_shoe(sid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _owned(db, Shoe, sid, user)
    p = db.get(Profile, user.id)
    if p.default_shoe_id == s.id:
        p.default_shoe_id = None
    db.delete(s)
    db.commit()
    return {"ok": True}


# ---------------- bike parts ----------------
@router.get("/bike-parts")
def list_bike(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return metrics.bike_stats(db, user.id, _today(db, user))


@router.post("/bike-parts")
def create_bike(body: BikePartIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = BikePart(user_id=user.id, **body.model_dump())
    db.add(b)
    db.commit()
    return metrics.row_dict(b)


@router.put("/bike-parts/{bid}")
def update_bike(bid: int, body: BikePartIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = _owned(db, BikePart, bid, user)
    for k, v in body.model_dump().items():
        setattr(b, k, v)
    db.commit()
    return metrics.row_dict(b)


@router.delete("/bike-parts/{bid}")
def delete_bike(bid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(_owned(db, BikePart, bid, user))
    db.commit()
    return {"ok": True}
