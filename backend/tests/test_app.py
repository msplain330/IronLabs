import io
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
from openpyxl import Workbook

from app import jobs
from app.db import SessionLocal
from app.integrations import strava, whoop
from app.integrations.common import save_tokens
from app.models import Activity, Connection, PlannedSession, Profile, RecoveryDay, User
from app.plans import build_plan, ironman_plan, marathon_plan
from conftest import H, register

TZ = ZoneInfo("America/Chicago")


def today():
    return datetime.now(TZ).date()


# ---------------- auth & security ----------------
def test_register_login_logout_and_me(client):
    register(client)
    assert client.get("/api/auth/me").json()["email"] == "micah@example.com"
    assert client.post("/api/auth/logout", headers=H).status_code == 200
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/login", json={"email": "micah@example.com", "password": "wrong password!"}, headers=H).status_code == 401
    r = client.post("/api/auth/login", json={"email": "MICAH@example.com", "password": "correct horse battery"}, headers=H)
    assert r.status_code == 200 and client.get("/api/auth/me").status_code == 200


def test_csrf_header_required(client):
    r = client.post("/api/auth/register", json={"email": "a@example.com", "password": "correct horse battery"})
    assert r.status_code == 403


def test_login_rate_limit(client):
    register(client)
    client.post("/api/auth/logout", headers=H)
    for _ in range(5):
        client.post("/api/auth/login", json={"email": "micah@example.com", "password": "nope nope nope"}, headers=H)
    r = client.post("/api/auth/login", json={"email": "micah@example.com", "password": "correct horse battery"}, headers=H)
    assert r.status_code == 429


def test_short_password_rejected_and_duplicate_email(client):
    assert client.post("/api/auth/register", json={"email": "x@example.com", "password": "short"}, headers=H).status_code == 422
    register(client)
    client.post("/api/auth/logout", headers=H)
    assert client.post("/api/auth/register", json={"email": "micah@example.com", "password": "another long pw"}, headers=H).status_code == 409


def test_users_cannot_see_each_others_data(client):
    register(client)
    a = client.post("/api/activities", json={"date": "2026-12-05", "sport": "Run", "distance_mi": 2.3, "duration_min": 20.3}, headers=H).json()
    client.post("/api/auth/logout", headers=H)
    register(client, "other@example.com")
    assert client.get("/api/activities").json() == []
    assert client.put(f"/api/activities/{a['id']}", json={"date": "2026-12-05", "sport": "Run", "distance_mi": 9}, headers=H).status_code == 404
    assert client.delete(f"/api/activities/{a['id']}", headers=H).status_code == 404


def test_security_headers(client):
    r = client.get("/api/health")
    assert r.headers["x-frame-options"] == "DENY" and "default-src 'self'" in r.headers["content-security-policy"]


# ---------------- plans ----------------
def test_marathon_plan_shape():
    days = marathon_plan(date(2027, 2, 28))
    assert len(days) == 84 and days[0].date == date(2026, 12, 7) and days[0].date.weekday() == 0
    assert days[-1].session == "MARATHON" and days[-1].run_miles == 26.2
    tune = [d for d in days if d.session == "Tune-up race"]
    assert len(tune) == 1 and tune[0].date == date(2027, 1, 17) and tune[0].run_miles == 14
    assert sum(d.run_miles for d in days) == 287.2


def test_ironman_plan_shape():
    days = ironman_plan(date(2027, 12, 5))
    assert len(days) == 280 and days[0].date == date(2027, 3, 1) and days[-1].date == date(2027, 12, 5)
    race = [d for d in days if d.session == "RACE DAY"]
    assert [d.date for d in race] == [date(2027, 9, 19), date(2027, 12, 5)]
    assert race[-1].details.startswith("IRONMAN") and "mid" not in race[0].details.lower()[:3]
    w23 = [d for d in days if d.week == 23]
    assert any("Fuel as on race day" in d.details for d in w23)


def test_combined_plan_skips_ironman_days_before_marathon():
    days = build_plan(date(2027, 2, 28), date(2027, 3, 21) + timedelta(days=7 * 30))  # Ironman plan would start before the marathon
    im = [d for d in days if d.plan == "ironman"]
    assert im and min(d.date for d in im) > date(2027, 2, 28)


# ---------------- profile, dashboard, logging ----------------
def _setup_profile(client, marathon=None):
    marathon = marathon or today() + timedelta(days=77)  # today = week 1, day 7 (long run)
    r = client.put("/api/profile", json={"marathon_date": marathon.isoformat(), "ironman_date": "2027-12-05",
                                         "half_time_min": 150, "easy_hr_ceiling": 150}, headers=H)
    assert r.status_code == 200, r.text
    return r.json()


def test_profile_generates_plan_and_paces(client):
    register(client)
    prof = _setup_profile(client, date(2027, 2, 28))
    assert prof["paces"]["half_pace"] == "11:27" and prof["paces"]["predicted_marathon"] == "5:12:44"
    plan = client.get("/api/plan?plan=marathon").json()["days"]
    assert len(plan) == 84
    im = client.get("/api/plan?plan=ironman").json()["days"]
    assert len(im) == 280
    r = client.put("/api/profile", json={"tuneup_distance_mi": 13.1, "tuneup_time_min": 138.5}, headers=H).json()
    assert r["paces"]["basis_source"] == "tune-up race" and r["paces"]["half_pace"] == "10:34"


def test_dashboard_and_log_planned_run(client):
    register(client)
    _setup_profile(client)
    shoe = client.post("/api/shoes?make_default=true", json={"name": "Mt. to Coast", "model": "Mt. to Coast", "retire_at": 500}, headers=H).json()
    d = client.get("/api/dashboard").json()
    assert d["today_session"]["session"] == "Long run" and d["today_session"]["run_miles"] == 6
    assert d["default_shoe_id"] == shoe["id"] and d["days_to_marathon"] == 77
    r = client.post("/api/log-planned-run", json={"duration_min": 75, "avg_hr": 140, "legs": 4}, headers=H).json()
    assert r["activity"]["distance_mi"] == 6 and r["activity"]["workout_type"] == "Long" and r["activity"]["shoe_id"] == shoe["id"]
    shoes = client.get("/api/shoes").json()
    assert shoes[0]["total_miles"] == 6 and shoes[0]["status"] == "Good"
    plan = client.get("/api/plan").json()["days"]
    assert plan[6]["logged_run_mi"] == 6
    assert client.get("/api/dashboard").json()["this_week"]["run_mi"] == 6


def test_activity_validation_and_duplicate_warning(client):
    register(client)
    assert client.post("/api/activities", json={"date": "2026-12-05", "sport": "Run"}, headers=H).status_code == 422
    assert client.post("/api/activities", json={"date": "2026-12-05", "sport": "Run", "distance_mi": 2, "rpe": 11}, headers=H).status_code == 422
    body = {"date": "2026-12-05", "sport": "Bike", "distance_mi": 7.6, "duration_min": 30}
    assert client.post("/api/activities", json=body, headers=H).json()["duplicate_warning"] is False
    assert client.post("/api/activities", json=body, headers=H).json()["duplicate_warning"] is True
    acts = client.get("/api/activities").json()
    assert len(acts) == 2 and acts[0]["pace"] == ""


def test_weekly_load_ratio_flags_big_jump(client):
    register(client)
    start = today() - timedelta(days=6 + 28)  # plan started 5 weeks ago
    _setup_profile(client, start + timedelta(days=83))
    for w, miles in enumerate([10, 10, 10, 10, 25]):
        client.post("/api/activities", json={"date": (start + timedelta(days=w * 7 + 1)).isoformat(), "sport": "Run",
                                             "distance_mi": miles, "duration_min": miles * 11}, headers=H)
    weeks = client.get("/api/weekly").json()
    assert weeks[1]["load_check"] == "OK" and weeks[4]["load_ratio"] == round(25 / 13.75, 2)
    assert weeks[4]["load_check"] == "High: cut back"
    plan = client.get("/api/plan").json()["days"]
    assert plan[1]["status"] == "Done" and plan[3]["status"] == "Missed"


def test_strength_template_and_save(client):
    register(client)
    t = client.get("/api/strength/template").json()
    assert t["workout"] == "A" and t["exercises"][1]["exercise"] == "Goblet squat" and t["exercises"][1]["last_weight"] is None
    r = client.post("/api/strength", json={"date": "2026-12-08", "workout": "A", "duration_min": 40,
                                           "exercises": [{"exercise": "Goblet squat", "weight_lb": 25, "sets": 3, "reps": "8-10"}]}, headers=H).json()
    assert r["next_workout"] == "B"
    t = client.get("/api/strength/template?workout=A").json()
    assert t["exercises"][1]["last_weight"] == 25
    assert client.get("/api/strength").json()[0]["reps"] == "8-10"
    assert [a["sport"] for a in client.get("/api/activities").json()] == ["Strength"]
    prog = client.get("/api/progress").json()
    assert prog["strength"] == [{"date": "2026-12-08", "Goblet squat": 25}]


def test_gear_status(client):
    register(client)
    s = client.post("/api/shoes", json={"name": "OnCloud", "start_miles": 330, "retire_at": 400}, headers=H).json()
    assert client.get("/api/shoes").json()[0]["status"] == "Replace soon"
    client.post("/api/activities", json={"date": "2026-12-05", "sport": "Run", "distance_mi": 75, "shoe_id": s["id"]}, headers=H)
    assert client.get("/api/shoes").json()[0]["status"] == "Retire"
    parts = client.get("/api/bike-parts").json()
    assert len(parts) == 8 and parts[0]["component"] == "Chain"
    for _ in range(2):
        client.post("/api/activities", json={"date": "2026-12-05", "sport": "Bike", "distance_mi": 850}, headers=H)
    chain = client.get("/api/bike-parts").json()[0]
    assert chain["status"] == "Check soon" and chain["miles_left"] == 300


def test_recovery_trends_and_fueling(client):
    register(client)
    t = today()
    for i in range(20):
        client.put("/api/recovery", json={"date": (t - timedelta(days=19 - i)).isoformat(), "recovery": 70,
                                          "hrv": 60 if i < 14 else 42, "resting_hr": 50}, headers=H)
    rec = client.get("/api/recovery").json()
    assert rec["rows"][0]["date"] == t.isoformat() and rec["rows"][0]["call"]["level"] == "green"
    assert rec["rows"][0]["trend"] == "HRV down: back off intensity"
    f = client.post("/api/fueling", json={"date": "2026-12-13", "duration_min": 75, "carbs_g": 25}, headers=H).json()
    assert f["carbs_per_hour"] == 20


# ---------------- integrations ----------------
def _mock(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_oauth_connect_and_callback(client, monkeypatch):
    register(client)
    r = client.get("/api/integrations/whoop/connect", follow_redirects=False)
    loc = r.headers["location"]
    assert loc.startswith("https://api.prod.whoop.com/oauth/oauth2/auth?") and "offline" in loc
    assert "redirect_uri=https%3A%2F%2Fhub.example.com%2Fapi%2Fintegrations%2Fwhoop%2Fcallback" in loc
    state = httpx.URL(loc).params["state"]
    monkeypatch.setattr(whoop, "exchange_code", lambda http, code: {"access_token": "AT", "refresh_token": "RT", "expires_in": 3600})
    monkeypatch.setattr(jobs, "sync_user", lambda db, uid: [])
    r = client.get(f"/api/integrations/whoop/callback?code=abc&state={state}", follow_redirects=False)
    assert r.headers["location"] == "/settings?connected=whoop"
    st = client.get("/api/integrations").json()
    assert st["whoop"]["connected"] and st["calendar_url"].startswith("https://hub.example.com/calendar/")
    with SessionLocal() as db:
        c = db.query(Connection).one()
        assert c.access_token != "AT"  # stored encrypted
    assert client.get("/api/integrations/whoop/callback?code=abc&state=tampered", follow_redirects=False).status_code == 400


def _connect(db, uid, provider, meta=None):
    c = save_tokens(db, uid, provider, {"access_token": "tok", "refresh_token": "ref", "expires_in": 3600})
    c.meta = meta or {}
    db.commit()
    return c


def test_strava_sync_merges_matches_shoes_and_falls_back_host(client):
    register(client)
    with SessionLocal() as db:
        uid = db.query(User).one().id
        _setup_profile(client)
        client.post("/api/shoes", json={"name": "Mt. to Coast", "model": "Mt. to Coast"}, headers=H)
        y = today() - timedelta(days=1)
        client.post("/api/activities", json={"date": y.isoformat(), "sport": "Run", "distance_mi": 2.3, "duration_min": 20.3}, headers=H)
        conn = _connect(db, uid, "strava")
        acts = [
            {"id": 111, "sport_type": "Run", "name": "Brick", "start_date": f"{y}T23:00:00Z", "start_date_local": f"{y}T17:00:00Z",
             "distance": 3740, "moving_time": 1218, "average_heartrate": 151.4, "gear_id": "g1", "workout_type": 0},
            {"id": 112, "sport_type": "Run", "name": "Long", "start_date": f"{today()}T13:00:00Z", "start_date_local": f"{today()}T07:00:00Z",
             "distance": 9656, "moving_time": 4500, "average_heartrate": 139, "gear_id": "g2", "workout_type": 2},
            {"id": 113, "sport_type": "VirtualRide", "name": "Zwift", "start_date": f"{today()}T20:00:00Z",
             "start_date_local": f"{today()}T14:00:00Z", "distance": 20000, "moving_time": 2700},
        ]
        calls = []

        def handler(req: httpx.Request):
            calls.append(str(req.url))
            if req.url.host == "www.strava.com":
                return httpx.Response(404, text="moved")
            if req.url.path.endswith("/athlete/activities"):
                return httpx.Response(200, json=acts if req.url.params["page"] == "1" else [])
            if "/gear/" in req.url.path:
                return httpx.Response(200, json={"name": {"g1": "Mt. to Coast", "g2": "Hoka Clifton 9"}[req.url.path.split("/")[-1]]})
            return httpx.Response(500)

        msg = strava.sync(db, conn, _mock(handler))
        assert "1 new" not in msg and "2 new, 1 matched" in msg and "Hoka Clifton 9" in msg
        rows = db.query(Activity).order_by(Activity.date, Activity.id).all()
        brick = rows[0]
        assert brick.source_id == "111" and brick.avg_hr == 151 and brick.shoe_id is not None
        long = next(a for a in rows if a.source_id == "112")
        assert long.workout_type == "Long" and long.distance_mi == 6.0
        assert next(a for a in rows if a.source_id == "113").sport == "Bike"
        assert conn.meta["base"] == "https://api-v3.strava.com/api/v3"
        assert "2 new" not in strava.sync(db, conn, _mock(handler))  # second sync adds nothing
        assert db.query(Activity).count() == 3


def test_whoop_sync_recovery_and_strain(client):
    register(client)
    t = today()
    with SessionLocal() as db:
        uid = db.query(User).one().id
        client.post("/api/activities", json={"date": t.isoformat(), "sport": "Run", "distance_mi": 6, "duration_min": 75}, headers=H)
        conn = _connect(db, uid, "whoop")
        data = {
            "/developer/v2/activity/sleep": [{"id": "s1", "nap": False, "end": f"{t}T12:30:00Z", "score": {
                "sleep_performance_percentage": 88, "respiratory_rate": 15.2,
                "stage_summary": {"total_in_bed_time_milli": 8 * 3.6e6, "total_awake_time_milli": 0.5 * 3.6e6, "total_no_data_time_milli": 0},
                "sleep_needed": {"baseline_milli": 7.5 * 3.6e6, "need_from_sleep_debt_milli": 0.5 * 3.6e6}}}],
            "/developer/v2/cycle": [{"id": 901, "score": {"strain": 12.34}}],
            "/developer/v2/recovery": [{"cycle_id": 901, "sleep_id": "s1", "created_at": f"{t}T12:40:00Z", "score_state": "SCORED",
                                        "score": {"recovery_score": 72, "hrv_rmssd_milli": 61.27, "resting_heart_rate": 51,
                                                  "spo2_percentage": 96.5, "skin_temp_celsius": 33.71}}],
            "/developer/v2/activity/workout": [
                {"id": "w-run", "sport_name": "running", "start": f"{t}T14:01:00Z", "end": f"{t}T15:16:00Z", "score_state": "SCORED",
                 "score": {"strain": 11.2, "average_heart_rate": 140}},
                {"id": "w-lift", "sport_name": "weightlifting", "start": f"{t}T22:00:00Z", "end": f"{t}T22:40:00Z", "score_state": "SCORED",
                 "score": {"strain": 6.1, "average_heart_rate": 110}}],
        }
        msg = whoop.sync(db, conn, _mock(lambda r: httpx.Response(200, json={"records": data[r.url.path]})), strava_connected=False)
        assert "1 recovery days" in msg and "1 workouts given strain" in msg and "1 new" in msg
        rec = db.query(RecoveryDay).one()
        assert (rec.recovery, rec.hrv, rec.sleep_hours, rec.sleep_need_hours, rec.strain) == (72, 61.3, 7.5, 8.0, 12.3)
        run = db.query(Activity).filter_by(sport="Run").one()
        assert run.whoop_strain == 11.2 and run.avg_hr == 140
        assert db.query(Activity).filter_by(sport="Strength", source="whoop").count() == 1
    d = client.get("/api/dashboard").json()
    assert d["recovery_today"]["call"]["level"] == "green"


def test_token_refresh_on_expiry(client):
    register(client)
    with SessionLocal() as db:
        uid = db.query(User).one().id
        conn = _connect(db, uid, "whoop")
        conn.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
        seen = {}

        def handler(r):
            if r.url.path.endswith("/oauth2/token"):
                seen["refresh"] = r.content.decode()
                return httpx.Response(200, json={"access_token": "new", "refresh_token": "r2", "expires_in": 3600})
            seen["auth"] = r.headers["authorization"]
            return httpx.Response(200, json={"records": []})

        whoop.sync(db, conn, _mock(handler), False)
        assert "grant_type=refresh_token" in seen["refresh"] and "scope=offline" in seen["refresh"] and seen["auth"] == "Bearer new"


# ---------------- email & calendar ----------------
def test_weekly_email_and_schedule(client, monkeypatch):
    register(client)
    _setup_profile(client)
    client.post("/api/shoes", json={"name": "OnCloud", "start_miles": 330, "retire_at": 400}, headers=H)
    prev = client.get("/api/email/preview").json()
    assert "Marathon week 1" in prev["subject"] and "OnCloud: Replace soon" in prev["html"] and "Next 7 days" in prev["html"]
    sent = []
    monkeypatch.setattr(jobs, "send_email", lambda to, s, h: sent.append(to))
    with SessionLocal() as db:
        sunday_8pm = datetime(2026, 12, 13, 20, 0, tzinfo=TZ).astimezone(timezone.utc)
        assert jobs.send_weekly_emails(db, sunday_8pm) == 1
        assert jobs.send_weekly_emails(db, sunday_8pm + timedelta(minutes=15)) == 0  # once per Sunday
        assert jobs.send_weekly_emails(db, datetime(2026, 12, 14, 20, 0, tzinfo=TZ).astimezone(timezone.utc)) == 0
    assert sent == ["micah@example.com"]


def test_calendar_feed(client):
    register(client)
    _setup_profile(client)
    url = client.get("/api/integrations").json()["calendar_url"]
    ics = client.get(url.replace("https://hub.example.com", "")).text
    assert ics.startswith("BEGIN:VCALENDAR") and "SUMMARY:Long run 6 mi" in ics and "TRIGGER:-PT5H" in ics
    assert "SUMMARY:Rest" not in ics and all(len(line.encode()) <= 75 for line in ics.split("\r\n"))
    new = client.post("/api/calendar/rotate", headers=H).json()["calendar_url"]
    assert client.get(url.replace("https://hub.example.com", "")).status_code == 404 and new != url


# ---------------- import ----------------
def _sheet_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Start Here"
    for r, (label, val) in enumerate([("Marathon race date", datetime(2027, 2, 28)), ("Ironman race date", datetime(2027, 12, 5)),
                                      ("Recent half marathon time (minutes)", 150), ("Tune-up race distance (mi)", None),
                                      ("Tune-up race time (minutes)", None), ("Pace basis: half-marathon equivalent (min)", 150),
                                      ("Easy-run heart-rate ceiling (bpm)", 148)], start=5):
        ws.cell(r, 2, label)
        ws.cell(r, 3, val)
    tl = wb.create_sheet("Training Log")
    tl.append(["Training Log"])
    tl.append(["One row per session"])
    tl.append(["Example (not counted):"])
    tl.append([datetime(2026, 12, 8), "Run", "Easy", 3, 40])
    tl.append(["Date", "Sport", "Workout type", "Distance (mi)", "Duration (min)", "Pace (min/mi)", "Shoe (runs)", "Effort RPE (1-10)",
               "Notes", "Avg HR (bpm)", "Legs feel (1-5)", "WHOOP strain", "Source ID", "Tips"])
    tl.append([datetime(2026, 12, 5), "Run", None, 2.3, 20.3, None, "Mt. to Coast", 6, "After bike in apartment gym", None, None, None, None, "Swims: ..."])
    tl.append([datetime(2026, 12, 5), "Bike", None, 7.6, 30, None, "Mt. to Coast", 7])
    st = wb.create_sheet("Shoe Tracker")
    st.append(["Shoe Tracker"])
    st.append([])
    st.append(["Shoe name (used in log)", "Brand & model", "Date started", "Starting miles", "Retire at (mi)"])
    st.append(["Mt. to Coast", "Mt. to Coast", None, 0, 500])
    st.append(["OnCloud", "OnCloud", None, 0, 400])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def test_import_google_sheet(client):
    register(client)
    files = {"file": ("Training Tracker.xlsx", _sheet_xlsx(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    r = client.post("/api/import/sheet", files=files, headers=H)
    assert r.status_code == 200, r.text
    assert r.json()["imported"] == {"profile": 4, "shoes": 2, "activities": 2, "strength_sets": 0, "recovery_days": 0,
                                    "fueling": 0, "bike_parts": 0}
    acts = client.get("/api/activities").json()
    run = next(a for a in acts if a["sport"] == "Run")
    assert run["shoe_name"] == "Mt. to Coast" and run["pace"] == "8:50"
    assert client.get("/api/profile").json()["easy_hr_ceiling"] == 148
    assert len(client.get("/api/plan").json()["days"]) == 84
    # importing again doesn't duplicate
    client.post("/api/import/sheet", files=files, headers=H)
    assert len(client.get("/api/activities").json()) == 2
    assert client.post("/api/import/sheet", files={"file": ("x.xlsx", b"not a zip", "text/plain")}, headers=H).status_code == 400


def test_account_delete_cascades(client):
    register(client)
    client.post("/api/activities", json={"date": "2026-12-05", "sport": "Bike", "distance_mi": 7.6}, headers=H)
    assert client.delete("/api/auth/account", headers=H).status_code == 200
    with SessionLocal() as db:
        assert db.query(User).count() == 0 and db.query(Activity).count() == 0 and db.query(Profile).count() == 0
