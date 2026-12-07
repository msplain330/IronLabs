"""Calculations that used to be spreadsheet formulas."""
from collections import defaultdict
from datetime import date, datetime, timedelta
from statistics import mean
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Activity, BikePart, PlannedSession, Profile, RecoveryDay, Shoe, StrengthSet


def today_for(profile: Profile) -> date:
    try:
        return datetime.now(ZoneInfo(profile.timezone)).date()
    except Exception:
        return datetime.utcnow().date()


def fmt_pace(sec: float) -> str:
    sec = int(round(sec))
    return f"{sec // 60}:{sec % 60:02d}"


def fmt_hms(sec: float) -> str:
    sec = int(round(sec))
    return f"{sec // 3600}:{(sec % 3600) // 60:02d}:{sec % 60:02d}"


# ---------------- paces ----------------
def pace_basis_min(p: Profile) -> float:
    if p.tuneup_distance_mi and p.tuneup_time_min and p.tuneup_distance_mi > 0 and p.tuneup_time_min > 0:
        return p.tuneup_time_min * (13.1 / p.tuneup_distance_mi) ** 1.06
    return p.half_time_min or 150


def paces(p: Profile) -> dict:
    basis = pace_basis_min(p)
    half_pace = basis * 60 / 13.1
    marathon = basis * 60 * (26.2 / 13.1) ** 1.06
    mp = marathon / 26.2
    return {
        "basis_min": round(basis, 1),
        "basis_source": "tune-up race" if basis != (p.half_time_min or 150) else "half marathon",
        "half_pace": fmt_pace(half_pace),
        "predicted_marathon": fmt_hms(marathon),
        "marathon_pace": fmt_pace(mp),
        "easy": f"{fmt_pace(mp + 60)} - {fmt_pace(mp + 120)}",
        "long": f"{fmt_pace(mp + 45)} - {fmt_pace(mp + 90)}",
        "tempo": f"{fmt_pace(half_pace - 20)} - {fmt_pace(half_pace)}",
        "mp_seconds": mp,
    }


# ---------------- readiness ----------------
def training_call(recovery: float | None) -> dict | None:
    if recovery is None:
        return None
    if recovery >= 67:
        return {"level": "green", "text": "Green: train as planned"}
    if recovery >= 34:
        return {"level": "yellow", "text": "Yellow: train, but keep easy days easy"}
    return {"level": "red", "text": "Red: swap for easy or rest"}


def recovery_with_trends(rows: list[RecoveryDay], today: date) -> list[dict]:
    """Rows sorted by date with 7-day averages, training call and trend flag vs. 30-day baselines."""
    rows = sorted(rows, key=lambda r: r.date)
    base = [r for r in rows if today - timedelta(days=30) < r.date <= today]
    hrv_base = _avg([r.hrv for r in base])
    rhr_base = _avg([r.resting_hr for r in base])
    out = []
    for r in rows:
        win = [x for x in rows if r.date - timedelta(days=7) < x.date <= r.date]
        hrv7, rhr7 = _avg([x.hrv for x in win]), _avg([x.resting_hr for x in win])
        flag = ""
        if rhr7 is not None and rhr_base is not None and rhr7 >= rhr_base + 5:
            flag = "Resting HR up: watch for fatigue or illness"
        elif hrv7 is not None and hrv_base is not None and hrv7 < hrv_base * 0.85:
            flag = "HRV down: back off intensity"
        out.append({**row_dict(r), "hrv_7d": _r(hrv7), "rhr_7d": _r(rhr7), "call": training_call(r.recovery), "trend": flag})
    return out


def baselines(rows: list[RecoveryDay], today: date) -> dict:
    base = [r for r in rows if today - timedelta(days=30) < r.date <= today]
    return {"hrv": _r(_avg([r.hrv for r in base])), "resting_hr": _r(_avg([r.resting_hr for r in base])),
            "sleep_hours": _r(_avg([r.sleep_hours for r in base]))}


# ---------------- weekly ----------------
def weekly_summary(db: Session, user_id: int, plan: str, today: date, mp_seconds: float = 720) -> list[dict]:
    planned = db.scalars(select(PlannedSession).where(PlannedSession.user_id == user_id, PlannedSession.plan == plan)
                         .order_by(PlannedSession.date)).all()
    if not planned:
        return []
    start, end = planned[0].date, planned[-1].date
    acts = db.scalars(select(Activity).where(Activity.user_id == user_id, Activity.date >= start, Activity.date <= end)).all()
    recs = db.scalars(select(RecoveryDay).where(RecoveryDay.user_id == user_id, RecoveryDay.date >= start, RecoveryDay.date <= end)).all()
    weeks: dict[int, list[PlannedSession]] = defaultdict(list)
    for p in planned:
        weeks[p.week].append(p)
    out: list[dict] = []
    for w in sorted(weeks):
        days = weeks[w]
        ws, we = days[0].date, days[-1].date
        a = [x for x in acts if ws <= x.date <= we]
        rec = [x for x in recs if ws <= x.date <= we]
        runs = [x for x in a if x.sport == "Run"]
        run_mi = sum(x.distance_mi or 0 for x in runs)
        hours = sum(x.duration_min or 0 for x in a if x.sport != "Rest") / 60
        planned_run = sum(d.run_miles for d in days)
        # Estimate: swim 2,000 yd/hr, run at marathon pace + 1:30/mi
        planned_hours = sum(d.swim_yd for d in days) / 2000 + sum(d.bike_min for d in days) / 60 + planned_run * (mp_seconds + 90) / 3600
        row = {
            "week": w, "start": ws.isoformat(), "end": we.isoformat(), "phase": days[0].phase,
            "focus": next((d.focus for d in days if d.focus), ""),
            "planned_run_mi": round(planned_run, 1),
            "planned_long_mi": max((d.run_miles for d in days if d.session in ("Long run", "MARATHON", "Tune-up race")), default=0),
            "planned_swim_yd": sum(d.swim_yd for d in days), "planned_bike_min": sum(d.bike_min for d in days),
            "planned_hours": round(planned_hours, 1),
            "run_mi": round(run_mi, 2), "longest_run_mi": round(max((x.distance_mi or 0 for x in runs), default=0), 2),
            "bike_mi": round(sum(x.distance_mi or 0 for x in a if x.sport == "Bike"), 1),
            "swim_yd": int(round(sum(x.distance_mi or 0 for x in a if x.sport == "Swim") * 1760)),
            "hours": round(hours, 1), "strength_sessions": sum(1 for x in a if x.sport == "Strength"),
            "avg_recovery": _r(_avg([x.recovery for x in rec])), "avg_hrv": _r(_avg([x.hrv for x in rec])),
            "avg_sleep_h": _r(_avg([x.sleep_hours for x in rec])), "avg_legs": _r(_avg([x.legs for x in a])),
            "current": ws <= today <= we, "past": we < today,
        }
        row["pct"] = round(row["run_mi"] / planned_run, 2) if planned_run else None
        out.append(row)
    key = "run_mi" if plan == "marathon" else "hours"
    planned_key = "planned_run_mi" if plan == "marathon" else "planned_hours"
    for i, row in enumerate(out):
        cur = row[key]
        prev = out[i - 1][key] if i > 0 else 0
        row["change"] = round(cur / prev - 1, 2) if i > 0 and cur and prev else None
        window = [out[j][key] for j in range(max(0, i - 3), i + 1)]
        row["load_ratio"] = round(cur / mean(window), 2) if i > 0 and cur and mean(window) else None
        lr = row["load_ratio"] or 0
        row["load_check"] = "" if not cur else ("High: cut back" if lr > 1.5 else "Caution: big jump" if lr > 1.3
                                                 else "Over plan" if row[planned_key] and cur > row[planned_key] * 1.15 else "OK")
    return out


def day_status(day: PlannedSession, logged_run_mi: float, today: date) -> str:
    if day.run_miles <= 0 or day.date >= today:
        return ""
    if logged_run_mi >= day.run_miles * 0.9:
        return "Done"
    return "Partial" if logged_run_mi > 0 else "Missed"


# ---------------- gear ----------------
def shoe_stats(db: Session, user_id: int) -> list[dict]:
    shoes = db.scalars(select(Shoe).where(Shoe.user_id == user_id).order_by(Shoe.retired, Shoe.id)).all()
    totals: dict[int, float] = defaultdict(float)
    for a in db.scalars(select(Activity).where(Activity.user_id == user_id, Activity.sport == "Run", Activity.shoe_id.is_not(None))):
        totals[a.shoe_id] += a.distance_mi or 0
    out = []
    for s in shoes:
        total = (s.start_miles or 0) + totals[s.id]
        pct = total / s.retire_at if s.retire_at else 0
        status = "Retired" if s.retired else "Retire" if pct >= 1 else "Replace soon" if pct >= 0.8 else "Good"
        out.append({**row_dict(s), "logged_miles": round(totals[s.id], 1), "total_miles": round(total, 1),
                    "miles_left": round((s.retire_at or 0) - total, 1), "pct": round(pct, 2), "status": status})
    return out


def bike_stats(db: Session, user_id: int, today: date) -> list[dict]:
    parts = db.scalars(select(BikePart).where(BikePart.user_id == user_id).order_by(BikePart.id)).all()
    rides = db.scalars(select(Activity).where(Activity.user_id == user_id, Activity.sport == "Bike")).all()
    out = []
    for b in parts:
        since = sum(r.distance_mi or 0 for r in rides if not b.installed_on or r.date >= b.installed_on)
        total = (b.start_miles or 0) + since
        pct = total / b.replace_at if b.replace_at else None
        due = b.replace_by is not None and today >= b.replace_by
        soon = b.replace_by is not None and today >= b.replace_by - timedelta(days=14)
        status = ("Replace" if (pct is not None and pct >= 1) or due else
                  "Check soon" if (pct is not None and pct >= 0.8) or soon else "Good")
        out.append({**row_dict(b), "miles_since_install": round(since, 1), "total_miles": round(total, 1),
                    "miles_left": round(b.replace_at - total, 1) if b.replace_at else None,
                    "pct": round(pct, 2) if pct is not None else None, "status": status})
    return out


# ---------------- progress ----------------
def progress(db: Session, user_id: int, today: date) -> dict:
    acts = db.scalars(select(Activity).where(Activity.user_id == user_id).order_by(Activity.date)).all()
    easy, long_runs = [], []
    for a in acts:
        if a.sport != "Run" or not a.distance_mi or not a.duration_min:
            continue
        pace = a.duration_min / a.distance_mi
        if a.workout_type in ("", "Easy", "Recovery"):
            easy.append({"date": a.date.isoformat(), "pace": round(pace, 2), "hr": a.avg_hr,
                         "beats_per_mile": round(pace * a.avg_hr) if a.avg_hr else None})
        if a.workout_type in ("Long", "Race"):
            long_runs.append({"date": a.date.isoformat(), "miles": a.distance_mi, "pace": round(pace, 2)})
    strength: dict[str, dict[str, float]] = defaultdict(dict)
    for s in db.scalars(select(StrengthSet).where(StrengthSet.user_id == user_id, StrengthSet.weight_lb.is_not(None))):
        d = s.date.isoformat()
        strength[d][s.exercise] = max(strength[d].get(s.exercise, 0), s.weight_lb or 0)
    rec = db.scalars(select(RecoveryDay).where(RecoveryDay.user_id == user_id)).all()
    return {
        "easy_runs": easy, "long_runs": long_runs,
        "strength": [{"date": d, **v} for d, v in sorted(strength.items())],
        "recovery": recovery_with_trends(rec, today),
    }


# ---------------- helpers ----------------
def _avg(xs):
    xs = [x for x in xs if x is not None]
    return mean(xs) if xs else None


def _r(x, nd=1):
    return round(x, nd) if x is not None else None


def row_dict(obj) -> dict:
    out = {}
    for c in obj.__table__.columns:
        v = getattr(obj, c.key)
        out[c.key] = v.isoformat() if isinstance(v, (date, datetime)) else v
    out.pop("user_id", None)
    return out
