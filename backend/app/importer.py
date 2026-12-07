"""One-time import from the Google Sheet tracker (File > Download > Microsoft Excel)."""
import io
from datetime import date, datetime

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Activity, BikePart, FuelingEntry, Profile, RecoveryDay, Shoe, StrengthSet
from .services import regenerate_plan


def _date(v) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str) and v.strip():
        for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y"):
            try:
                return datetime.strptime(v.strip(), fmt).date()
            except ValueError:
                pass
    return None


def _num(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _int(v):
    n = _num(v)
    return int(round(n)) if n is not None else None


def _str(v) -> str:
    return "" if v is None else str(v).strip()


def _table(ws, first_header: str):
    """Yield dicts for rows under the header row whose first cell equals first_header."""
    header_row, headers = None, []
    for r in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 60)):
        if _str(r[0].value) == first_header:
            header_row = r[0].row
            headers = [_str(c.value) for c in r]
            break
    if header_row is None:
        return
    for r in ws.iter_rows(min_row=header_row + 1, max_row=ws.max_row, values_only=True):
        row = {h: r[i] if i < len(r) else None for i, h in enumerate(headers) if h}
        if all(v in (None, "") for v in row.values()):
            continue
        yield row


def import_sheet(db: Session, user_id: int, data: bytes) -> dict:
    wb = load_workbook(io.BytesIO(data), data_only=True, read_only=False)
    counts = {"profile": 0, "shoes": 0, "activities": 0, "strength_sets": 0, "recovery_days": 0, "fueling": 0, "bike_parts": 0}
    p = db.get(Profile, user_id)

    if "Start Here" in wb.sheetnames:
        ws = wb["Start Here"]
        labels = {_str(ws.cell(r, 2).value): ws.cell(r, 3).value for r in range(1, 40)}
        mapping = {"Marathon race date": ("marathon_date", _date), "Ironman race date": ("ironman_date", _date),
                   "Recent half marathon time (minutes)": ("half_time_min", _num),
                   "Tune-up race distance (mi)": ("tuneup_distance_mi", _num),
                   "Tune-up race time (minutes)": ("tuneup_time_min", _num),
                   "Easy-run heart-rate ceiling (bpm)": ("easy_hr_ceiling", _int)}
        for label, (attr, conv) in mapping.items():
            if label in labels and conv(labels[label]) is not None:
                setattr(p, attr, conv(labels[label]))
                counts["profile"] += 1

    shoes_by_name = {s.name.lower(): s for s in db.scalars(select(Shoe).where(Shoe.user_id == user_id))}
    if "Shoe Tracker" in wb.sheetnames:
        for row in _table(wb["Shoe Tracker"], "Shoe name (used in log)"):
            name = _str(row.get("Shoe name (used in log)"))
            if not name or name.lower() in shoes_by_name:
                continue
            s = Shoe(user_id=user_id, name=name, model=_str(row.get("Brand & model")) if _str(row.get("Brand & model")) != "Enter brand/model" else "",
                     started_on=_date(row.get("Date started")), start_miles=_num(row.get("Starting miles")) or 0,
                     retire_at=_num(row.get("Retire at (mi)")) or 400)
            db.add(s)
            db.flush()
            shoes_by_name[name.lower()] = s
            counts["shoes"] += 1
        if not p.default_shoe_id and shoes_by_name:
            p.default_shoe_id = next(iter(shoes_by_name.values())).id

    if "Training Log" in wb.sheetnames:
        existing = {(a.date, a.sport, round(a.distance_mi or 0, 2)) for a in db.scalars(select(Activity).where(Activity.user_id == user_id))}
        for row in _table(wb["Training Log"], "Date"):
            d, sport = _date(row.get("Date")), _str(row.get("Sport"))
            if not d or sport not in ("Run", "Bike", "Swim", "Strength", "Cross-train", "Rest"):
                continue
            dist = _num(row.get("Distance (mi)"))
            key = (d, sport, round(dist or 0, 2))
            if key in existing:
                continue
            src = _str(row.get("Source ID"))
            shoe = shoes_by_name.get(_str(row.get("Shoe (runs)")).lower()) if sport == "Run" else None
            source, source_id = "import", None
            if src.startswith("strava:"):
                source, source_id = "strava", src.split(":", 1)[1]
            elif src.startswith("whoop:"):
                source, source_id = "whoop", src.split(":", 1)[1]
            db.add(Activity(user_id=user_id, date=d, sport=sport, workout_type=_str(row.get("Workout type")), distance_mi=dist,
                            duration_min=_num(row.get("Duration (min)")), shoe_id=shoe.id if shoe else None,
                            rpe=_int(row.get("Effort RPE (1-10)")), avg_hr=_int(row.get("Avg HR (bpm)")),
                            legs=_int(row.get("Legs feel (1-5)")), whoop_strain=_num(row.get("WHOOP strain")),
                            notes=_str(row.get("Notes")), source=source, source_id=source_id))
            existing.add(key)
            counts["activities"] += 1

    if "Strength Log" in wb.sheetnames:
        for row in _table(wb["Strength Log"], "Date"):
            d, ex = _date(row.get("Date")), _str(row.get("Exercise"))
            if not d or not ex:
                continue
            db.add(StrengthSet(user_id=user_id, date=d, workout=(_str(row.get("Workout")) or "A")[:1].upper(), exercise=ex,
                               weight_lb=_num(row.get("Weight (lb)")), sets=_int(row.get("Sets")), reps=_str(row.get("Reps")),
                               notes=_str(row.get("Notes"))))
            counts["strength_sets"] += 1

    if "Recovery" in wb.sheetnames:
        for row in _table(wb["Recovery"], "Date"):
            d = _date(row.get("Date"))
            if not d or _num(row.get("Recovery (%)")) is None and _num(row.get("HRV (ms)")) is None:
                continue
            r = db.scalar(select(RecoveryDay).where(RecoveryDay.user_id == user_id, RecoveryDay.date == d)) or RecoveryDay(user_id=user_id, date=d, source="import")
            db.add(r)
            r.recovery, r.hrv, r.resting_hr = _num(row.get("Recovery (%)")), _num(row.get("HRV (ms)")), _num(row.get("Resting HR (bpm)"))
            r.sleep_performance, r.sleep_hours = _num(row.get("Sleep performance (%)")), _num(row.get("Hours asleep"))
            r.sleep_need_hours, r.strain = _num(row.get("Sleep needed (h)")), _num(row.get("Day strain"))
            r.respiratory_rate, r.spo2, r.skin_temp_c = _num(row.get("Respiratory rate")), _num(row.get("SpO2 (%)")), _num(row.get("Skin temp (C)"))
            counts["recovery_days"] += 1

    if "Fueling Log" in wb.sheetnames:
        for row in _table(wb["Fueling Log"], "Date"):
            d = _date(row.get("Date"))
            if not d:
                continue
            db.add(FuelingEntry(user_id=user_id, date=d, session=_str(row.get("Session")) or "Long run",
                                distance_mi=_num(row.get("Distance (mi)")), duration_min=_num(row.get("Duration (min)")),
                                pre_food=_str(row.get("Pre-workout food & timing")), carbs_g=_num(row.get("Carbs during (g)")),
                                fluids_oz=_num(row.get("Fluids (oz)")), sodium_mg=_num(row.get("Sodium (mg)")),
                                products=_str(row.get("Products used")), stomach=_int(row.get("Stomach (1-5)")),
                                energy=_int(row.get("Energy (1-5)")), notes=_str(row.get("Notes"))))
            counts["fueling"] += 1

    if "Bike Gear" in wb.sheetnames:
        parts = {b.component.lower(): b for b in db.scalars(select(BikePart).where(BikePart.user_id == user_id))}
        for row in _table(wb["Bike Gear"], "Component"):
            comp = _str(row.get("Component"))
            if not comp:
                continue
            b = parts.get(comp.lower())
            if not b:
                b = BikePart(user_id=user_id, component=comp)
                db.add(b)
                parts[comp.lower()] = b
                counts["bike_parts"] += 1
            b.model = _str(row.get("Brand & model")) or b.model
            b.installed_on = _date(row.get("Installed on")) or b.installed_on
            b.start_miles = _num(row.get("Starting miles")) or 0
            b.replace_at = _num(row.get("Replace at (mi)")) or b.replace_at
            b.replace_by = _date(row.get("Or replace by (date)")) or b.replace_by
            b.notes = _str(row.get("Notes")) or b.notes

    db.commit()
    if p.marathon_date or p.ironman_date:
        regenerate_plan(db, p)
    return counts
