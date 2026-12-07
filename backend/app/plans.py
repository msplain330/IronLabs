"""Training plan generator: a 12-week marathon plan and a 40-week Ironman plan.

Plans are templates keyed to each user's race dates. Regenerating replaces only future,
not-yet-reached days, so history stays put if dates change mid-plan.
"""
import re
from dataclasses import dataclass, field
from datetime import date, timedelta

MARATHON_WEEKS = 12
IRONMAN_WEEKS = 40


@dataclass
class PlanDay:
    date: date
    plan: str
    week: int
    phase: str
    session: str
    details: str
    run_miles: float = 0
    swim_yd: int = 0
    bike_min: int = 0
    strength: str = ""
    focus: str = ""


# ---------------- Marathon ----------------
_TUE = [3, 3, 4, 4, 3, 4, 4, 5, 4, 5, 4, 3]
_THU = [3, 4, 4, 5, 3, 5, 5, 6, 5, 6, 5, 3]
_SAT = [3, 3, 3, 4, 3, 3, 4, 4, 3, 4, 3, 2]
_SUN = [6, 7, 8, 10, 7, 14, 14, 16, 10, 18, 12, 26.2]
_THU_D = [
    "3 mi easy + 4 x 20s strides at the end.",
    "4 mi: 1 easy, 4 x 3 min @ tempo (2 min easy jog between), easy to finish.",
    "4 mi: 1 easy, 2 @ marathon pace, 1 easy.",
    "5 mi: 1 easy, 3 x 6 min @ tempo (2 min jog between), easy to finish.",
    "Cutback week. 3 mi easy + 6 x 20s strides.",
    "5 mi easy + 4 x 20s strides. Light week: race on Sunday.",
    "5 mi: 1 easy, 3 @ marathon pace, 1 easy.",
    "6 mi: 1 easy, 2 x 15 min @ tempo (3 min jog between), easy to finish.",
    "Cutback week. 5 mi: 2 easy, 2 @ marathon pace, 1 easy.",
    "6 mi: 1 easy, 4 @ marathon pace, 1 easy. Biggest workout of the block.",
    "Taper. 5 mi: 1 easy, 3 @ marathon pace, 1 easy.",
    "Race week. 3 mi: 2 easy with 4 strides, 1 @ marathon pace. Stay off your feet otherwise.",
]
_SUN_D = [
    "Long run, easy pace. Run-walk is fine.",
    "Long run, easy pace.",
    "Long run, easy pace.",
    "Long run, easy pace. Note how you feel at miles 8-10.",
    "Cutback long run. Easy, recover.",
    "TUNE-UP RACE: 1 mi warm-up + half marathon, hard but controlled. No half nearby? Race a 10K and add easy miles to reach 12. Enter the result in Settings.",
    "Long run with race fueling. Run-walk welcome.",
    "Long run. Last 2 mi at marathon pace if you feel good.",
    "Cutback long run. Easy.",
    "Peak long run. Full dress rehearsal: race shoes, kit, breakfast, fueling.",
    "Taper long run, easy. Last 2 mi at marathon pace.",
    "RACE DAY. Start 10-15 sec/mi slower than marathon pace for the first 3 miles, fuel early, finish strong.",
]
_STR_TUE = ["Workout A (Foundation)"] * 5 + ["Workout A (Strength)"] * 5 + ["Workout A, 2 sets, lighter", "Bodyweight A only, 2 sets"]
_STR_THU = ["Workout B (Foundation)"] * 5 + ["Workout B (Strength)"] * 5 + ["Skip (taper)", "None (race week)"]
_STRIDES_TUE = {5, 6, 7, 9}


def marathon_plan(race_day: date) -> list[PlanDay]:
    start = race_day - timedelta(days=MARATHON_WEEKS * 7 - 1)
    days: list[PlanDay] = []
    for w in range(MARATHON_WEEKS):
        phase = "Base" if w < 5 else "Build" if w < 10 else "Taper"
        last = w == MARATHON_WEEKS - 1
        sunday = "MARATHON" if last else "Tune-up race" if w == 5 else "Long run"
        week = [
            ("Rest", 0, "Rest. Optional 10 min mobility: hips, calves, foam roll.", ""),
            ("Easy run", _TUE[w], f"{_TUE[w]} mi easy pace." + (" Add 4 strides at the end." if w in _STRIDES_TUE else ""), _STR_TUE[w]),
            ("Cross-train", 0, "20-30 min very easy bike or swim, or rest." if last else "30-45 min easy bike or swim (no running). Early Ironman prep.", ""),
            ("Quality run", _THU[w], _THU_D[w], _STR_THU[w]),
            ("Rest", 0, "Rest.", ""),
            ("Shakeout" if last else "Easy run", _SAT[w], "2 mi very easy + 2 strides. Lay out race gear." if last else f"{_SAT[w]} mi easy pace.", ""),
            (sunday, _SUN[w], _SUN_D[w], ""),
        ]
        for d, (session, miles, details, strength) in enumerate(week):
            days.append(PlanDay(start + timedelta(days=w * 7 + d), "marathon", w + 1, phase, session, details,
                                run_miles=float(miles), strength=strength))
    return days


# ---------------- Ironman ----------------
# week: (swim yd, bike hrs, long ride hrs, run mi, long run mi, brick mi, focus)
_IM = {
    1: (2000, 2, 1, 0, 0, 0, "Marathon recovery. No running; easy spins and swim technique (lessons or a masters group)."),
    2: (3000, 2.5, 1.25, 6, 0, 0, "Short easy runs only if your legs feel normal."),
    3: (4000, 3, 1.5, 12, 5, 0, "Get a bike fit before the hours build."),
    4: (4500, 3.5, 1.75, 14, 6, 0, "Work toward swimming 1,500 yd nonstop."),
    5: (5000, 4, 2, 15, 6, 0, ""), 6: (5500, 4.5, 2, 16, 7, 0, ""),
    7: (4000, 3, 1.5, 12, 5, 0, "Recovery week."),
    8: (6000, 4.5, 2.25, 17, 7, 1, "First short brick runs off the bike."),
    9: (6000, 5, 2.5, 18, 8, 1, ""),
    10: (6500, 5.5, 2.5, 19, 8, 1.5, "Goal: 1,500 yd nonstop swim by the end of this block."),
    11: (4500, 3.5, 1.75, 13, 6, 1, "Recovery week."),
    12: (7000, 5.5, 2.75, 19, 9, 1.5, "Optional sprint triathlon around here."),
    13: (7000, 6, 3, 20, 10, 1.5, "Start open-water swims once the water is warm enough."),
    14: (7500, 6.5, 3.25, 21, 10, 2, ""), 15: (8000, 7, 3.5, 22, 11, 2, ""),
    16: (5500, 5, 2.5, 16, 8, 1, "Recovery week."),
    17: (8000, 7, 3.5, 22, 11, 2, "Optional Olympic-distance race."),
    18: (8500, 7.5, 3.75, 23, 12, 2, ""),
    19: (9000, 8, 4, 24, 12, 2.5, "Register for a 70.3 in week 29 if you haven't."),
    20: (6000, 5.5, 2.75, 17, 9, 1.5, "Recovery week."),
    21: (9000, 8, 4, 24, 13, 2.5, ""), 22: (9000, 8.5, 4, 25, 13, 3, ""),
    23: (9500, 9, 4.5, 24, 14, 3, "Race-specific block: longer steady rides and weekly bricks."),
    24: (10000, 9.5, 4.75, 25, 14, 3, ""), 25: (10500, 10, 5, 26, 15, 3, ""),
    26: (7000, 6.5, 3, 18, 10, 2, "Recovery week."),
    27: (10500, 10.5, 5, 26, 15, 3.5, "Wetsuit swims: practice sighting and starts."),
    28: (11000, 11, 5.5, 27, 16, 3.5, ""),
    29: (6000, 5, 1, 14, 0, 0, "RACE: 70.3 tune-up (1.2 mi swim, 56 mi bike, 13.1 mi run). Race at Ironman effort or a bit harder and practice your full race nutrition."),
    30: (6000, 5, 2.5, 14, 8, 1, "Recovery week after the 70.3."),
    31: (11000, 11.5, 5.5, 27, 16, 4, ""), 32: (11500, 12, 6, 28, 16, 4, ""),
    33: (12000, 12.5, 6, 28, 17, 4, "Peak block: swim the full 4,200 yd at least once."),
    34: (12000, 13, 6.5, 30, 18, 5, "Longest ride (100-112 mi) at race effort with full race nutrition."),
    35: (8000, 8, 4, 20, 12, 2, "Recovery week."),
    36: (12000, 13, 6.5, 29, 18, 6, "Big brick: long ride + 6 mi run off the bike."),
    37: (11000, 11, 5.5, 26, 16, 4, "Last big week. Lock in pacing, nutrition and gear."),
    38: (9000, 8.5, 4, 20, 13, 3, "Taper: less volume, keep some race-pace efforts."),
    39: (7000, 6, 3, 15, 10, 2, "Taper. Sleep and eat well; nothing new."),
    40: (4500, 3, 1, 8, 0, 0, "RACE: IRONMAN (2.4 mi swim, 112 mi bike, 26.2 mi run). Start conservatively, eat and drink early on the bike, and walk the aid stations if needed."),
}


def ironman_phase(w: int) -> str:
    return "Recovery" if w <= 3 else "Base 1" if w <= 12 else "Base 2" if w <= 22 else "Build" if w <= 32 else "Peak" if w <= 37 else "Taper"


def ironman_week_targets(w: int) -> dict:
    s, bh, lr, r, lrun, br, focus = _IM[w]
    return {"swim_yd": s, "bike_hrs": bh, "long_ride_hrs": lr, "run_mi": r, "long_run_mi": lrun, "brick_mi": br, "focus": focus}


def _yd(x: float) -> str:
    return f"{int(round(x, -2)):,}"


def ironman_plan(race_day: date) -> list[PlanDay]:
    start = race_day - timedelta(days=IRONMAN_WEEKS * 7 - 1)  # Monday, 40 weeks out
    days: list[PlanDay] = []
    for w in range(1, IRONMAN_WEEKS + 1):
        s, bh, lr, r, lrun, br, focus = _IM[w]
        race = focus.startswith("RACE:")
        mid = max(0.0, bh - lr)
        bmin = int(round(mid * 30 / 5) * 5)
        wed = round(max(0, r - lrun - br) * 0.55)
        fri = max(0, r - lrun - br - wed)
        phase = ironman_phase(w)

        def fmt(n: float) -> str:
            return f"{n:g}"

        mon = "Rest" if s == 0 else f"{_yd(s * 0.3)} yd easy swim: drills + aerobic sets." + (" Strength A after." if w <= 22 else "")
        tue = "Rest" if mid == 0 else f"Bike {bmin} min with 4-6 x 4 min hard (2 min easy between)."
        wedd = "Strength B only." if wed == 0 else f"Run {wed} mi " + ("easy with 6 strides" if w <= 12 else "with tempo or race-pace segments") + ". Strength B after."
        thu = (("" if s == 0 else f"Swim {_yd(s * 0.35)} yd with a main set at race effort.") +
               ("" if mid == 0 else f" Easy bike {bmin} min.")).strip() or "Rest"
        frid = (("" if s == 0 else f"{_yd(s * 0.35)} yd easy swim.") + ("" if fri == 0 else f" Easy run {fmt(fri)} mi.")).strip() or "Rest"
        if race:
            sat = "Short spin 30-45 min with a few race-pace efforts. Lay out your race gear."
            sun = focus[6:]
        else:
            sat = "Rest" if lr == 0 else f"Long ride {lr:.1f} hr at steady effort" + (
                "." if br == 0 else f", then run {fmt(br)} mi off the bike (brick).") + " Practice race fueling."
            sun = "Rest" if lrun == 0 else f"Long run {fmt(lrun)} mi easy." + (" Fuel as on race day." if w >= 23 else "")
        sessions = [
            ("Swim", mon, 0, int(round(s * 0.3, -2)), 0, "Strength A" if w <= 22 and s else ""),
            ("Bike intervals", tue, 0, 0, bmin, ""),
            ("Run + strength", wedd, wed, 0, 0, "Strength B"),
            ("Swim + bike", thu, 0, int(round(s * 0.35, -2)), bmin, ""),
            ("Swim + run", frid, fri, int(round(s * 0.35, -2)), 0, ""),
            ("Long ride + brick", sat, 0 if race else br, 0, 40 if race else int(lr * 60), ""),
            ("RACE DAY" if race else "Long run", sun, 0 if race else lrun, 0, 0, ""),
        ]
        for d, (session, details, run_mi, swim, bike, strength) in enumerate(sessions):
            days.append(PlanDay(start + timedelta(days=(w - 1) * 7 + d), "ironman", w, phase, session, details,
                                run_miles=float(run_mi), swim_yd=swim, bike_min=bike, strength=strength,
                                focus=focus if d == 0 else ""))
    return days


def build_plan(marathon_date: date | None, ironman_date: date | None) -> list[PlanDay]:
    days: list[PlanDay] = []
    if marathon_date:
        days += marathon_plan(marathon_date)
    if ironman_date:
        im = ironman_plan(ironman_date)
        if marathon_date:
            im = [d for d in im if d.date > marathon_date]
        days += im
    return days


RUN_IN_DETAILS = re.compile(r"(?:Long run|Run|Easy run|run) (\d+(?:\.\d+)?) mi")


def run_type_for(session: str, details: str) -> str:
    if session.startswith("Long"):
        return "Long"
    if session in ("MARATHON", "Tune-up race", "RACE DAY"):
        return "Race"
    if session == "Quality run":
        if re.search("tempo", details, re.I):
            return "Tempo"
        if re.search("marathon pace", details, re.I):
            return "Marathon pace"
        return "Strides"
    return "Easy"


# ---------------- Strength ----------------
STRENGTH = {
    "A": [
        ("Pogo hops (weeks 6-10 only)", 3, "15"), ("Goblet squat", 3, "8-10"), ("Bulgarian split squat", 3, "8 / leg"),
        ("Single-leg Romanian deadlift", 3, "8 / leg"), ("Single-leg calf raise (straight knee)", 3, "12-15 / leg"),
        ("Side plank", 3, "30-45s / side"), ("Dead bug", 3, "8 / side"),
    ],
    "B": [
        ("Romanian deadlift (dumbbell or kettlebell)", 3, "8-10"), ("Step-ups (knee-height box)", 3, "8 / leg"),
        ("Hip thrust or glute bridge", 3, "10-12"), ("Bent-knee calf raise (soleus)", 3, "15"),
        ("Lateral band walk", 2, "12 steps each way"), ("Push-ups", 3, "8-12"),
        ("Single-arm dumbbell row", 3, "10 / arm"), ("Pallof press", 2, "10 / side"),
    ],
}

DEFAULT_BIKE_PARTS = [
    ("Chain", 2000, "Check with a chain checker; replace at 0.5% stretch to protect the cassette."),
    ("Front tire", 2500, "Replace sooner if it's cut or the tread is squared off."),
    ("Rear tire", 2000, "Wears about twice as fast as the front."),
    ("Cassette", 6000, "Usually lasts 2-3 chains."),
    ("Brake pads", 2000, "Check monthly; replace when the grooves are gone."),
    ("Bar tape", 3000, "Replace when torn or slick."),
    ("Cleats", 3000, "Replace when worn or when your foot feels loose."),
    ("Tubeless sealant", None, "No miles: set a replace-by date about 3 months after you top it up."),
]
