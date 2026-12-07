# Training Hub

A web app for the Feb 28, 2027 marathon → Ironman build: daily plan, one-tap logging, weekly mileage and load checks, strength workouts, shoe and bike-part mileage, fueling practice, WHOOP recovery, Strava auto-import, a weekly email, and a calendar feed. It works for several people; each person has their own plan and data. On a phone it installs like an app ("Add to Home Screen").

**Stack:** FastAPI + SQLAlchemy + Alembic (Python 3.13), React + Vite (TypeScript), Postgres, and a small worker for syncing and email. Everything ships as one Docker image.

---

## 1. Run it on your computer (5 minutes)

You need Docker Desktop.

```bash
cp .env.example .env
# Edit .env: set SECRET_KEY (command is in the file). Leave the rest for now.
docker compose up -d --build
```

Open http://localhost:8000, create your account, then go to **Settings → Import from your Google Sheet** and upload the Sheet (in Google Sheets: File → Download → Microsoft Excel). That brings over your race dates, paces, shoes, training log, strength, recovery, fueling and bike gear.

Stop with `docker compose down` (your data stays in the `pgdata` volume).

## 2. Put it on the internet

Pick one. All of them need HTTPS, which these hosts give you automatically.

### Option A: Deploy for free (Render + Neon + GitHub Actions)

Costs $0. Trade-off: Render's free tier puts the app to sleep after ~15 minutes without visitors, so the first open after a break takes 30–60 seconds. An hourly GitHub Actions job wakes it to run the WHOOP/Strava sync and the Sunday email.

**1. Database (Neon, free Postgres)**
1. Sign up at https://neon.tech and create a project (pick the region closest to you, e.g. US East).
2. On the project dashboard click **Connect**, and copy the connection string. It looks like
   `postgresql://neondb_owner:...@ep-xxxx.us-east-2.aws.neon.tech/neondb?sslmode=require`.
   Either the pooled or the direct string works. Keep it private: it contains the database password.

**2. App (Render, free web service)**
1. Sign up at https://render.com with your GitHub account.
2. **New → Blueprint**, pick this repo. Render reads `render.yaml`.
3. When it asks for `DATABASE_URL`, paste the Neon string. Leave the WHOOP, Strava and SMTP values blank for now (sections 3–5 explain them; you can add them later under the service's **Environment** tab).
4. Click **Apply**. The first build takes a few minutes. The app creates its tables on startup.
5. Open the address Render shows (e.g. `https://ironlabs.onrender.com`), create your account, then turn off sign-ups if you want (`ALLOW_SIGNUP=false` in Environment).

**3. Hourly jobs (GitHub Actions, free)**
1. In Render, open the service's **Environment** tab and copy the generated `CRON_SECRET`.
2. In GitHub: this repo → **Settings → Secrets and variables → Actions → New repository secret**. Add:
   - `APP_URL`: your Render address, no trailing slash
   - `CRON_SECRET`: the value from step 1
3. **Actions → Scheduled jobs → Run workflow** to test it. A green check means the app answered.

Notes: GitHub pauses scheduled workflows after 60 days without any repo activity; it emails you, and one click re-enables it. Render's free plan includes 750 hours a month, enough for one service. To remove the sleep, change `plan: free` to `plan: starter` in `render.yaml` (paid).

### Option B: Any server with Docker (DigitalOcean, Lightsail, a home server)

```bash
git clone <your repo> training-hub && cd training-hub
cp .env.example .env    # set BASE_URL=https://your-domain, ENVIRONMENT=production, SECRET_KEY, POSTGRES_PASSWORD
docker compose up -d --build
```

Put a reverse proxy with HTTPS in front of port 8000. With Caddy, the whole config is:

```
your-domain.com {
    reverse_proxy localhost:8000
}
```

### Option C: Fly.io, Railway, Azure Container Apps, etc.

Deploy the `Dockerfile` twice from the same image:
- **web:** default command (runs migrations, then serves on `$PORT`)
- **worker:** command `python -m app.worker`

Or run a single service with `RUN_SCHEDULER=true` instead of the worker.

Give both the same environment variables and a Postgres `DATABASE_URL`.

## 3. Connect WHOOP

1. Go to https://developer.whoop.com, sign in, and create an app.
2. **Redirect URL:** `https://YOUR-DOMAIN/api/integrations/whoop/callback` (for local testing: `http://localhost:8000/api/integrations/whoop/callback`).
3. **Scopes:** read:recovery, read:sleep, read:cycles, read:workout (the app also asks for `offline` so it can keep syncing).
4. Put the Client ID and Client Secret in `WHOOP_CLIENT_ID` / `WHOOP_CLIENT_SECRET` and restart.
5. In the app: **Settings → Connect WHOOP** and approve on WHOOP's page.

What it pulls: recovery %, HRV, resting HR, sleep hours/need/performance, day strain, and workouts. Strain and average HR are added to the matching logged sessions. If Strava isn't connected, WHOOP workouts are added to your log too.

One WHOOP app serves everyone who uses your site. Each person connects their own WHOOP account.

## 4. Connect Strava

1. Go to https://www.strava.com/settings/api and create an app. (Strava requires a Strava subscription for API apps.)
2. **Authorization Callback Domain:** just the host, e.g. `your-domain.com` (or `localhost`).
3. Put the Client ID and Client Secret in `STRAVA_CLIENT_ID` / `STRAVA_CLIENT_SECRET` and restart.
4. In the app: **Settings → Connect Strava**.

Runs, rides and swims import automatically with distance, time, heart rate and elevation. If a Strava activity matches one you logged by hand (same day and sport, within 0.25 mi), they're merged instead of doubled. Shoes you've set in Strava are matched to shoes of the same name in the app.

New Strava apps start at "single player" capacity (only the app owner can connect). To let friends connect, request more athletes in the Strava API settings.

## 5. Weekly email

Set the `SMTP_*` values. Any provider works; for Gmail, create an App Password (Google Account → Security → App passwords) and use `smtp.gmail.com`, port 587, your address and the app password.

Each person can turn the email on in Settings. It goes out Sunday evening (7 PM in their time zone) with last week's totals vs. plan, load check, WHOOP averages, next week's key sessions and shoe warnings. **Settings → Preview** shows it without sending.

## 6. Calendar

**Settings → Calendar** shows a private link. Subscribe from Google Calendar (Other calendars → + → From URL) or Apple Calendar (File → New Calendar Subscription). Every planned session appears as an all-day event with the details, and updates when the plan changes. **Make a new link** turns off the old one.

---

## How it works

| Piece | What it does |
|---|---|
| `backend/app/plans.py` | Builds the 12-week marathon plan (tune-up race in week 6) and the 40-week Ironman plan (70.3 in week 29) from each person's race dates |
| `backend/app/metrics.py` | Paces (Riegel from your half or tune-up), weekly planned vs. logged, load ratio (this week ÷ 4-week average), WHOOP training call and trend flags, shoe and bike-part wear |
| `backend/app/integrations/` | WHOOP v2 and Strava v3 OAuth + sync, with token refresh and encrypted token storage |
| `backend/app/jobs.py`, `worker.py` | Hourly sync for everyone, Sunday email, calendar feed |
| `backend/app/routers/cron.py`, `.github/workflows/cron.yml` | `POST /api/cron/run` (needs `CRON_SECRET`) so an hourly GitHub Action can wake a sleeping free host and run the jobs |
| `backend/app/importer.py` | One-time import from the Google Sheet's .xlsx |
| `frontend/src/pages/` | Today, Log, Plan, Weekly, Progress, Recovery, Strength, Gear, Fueling, Settings |

**Security:** Argon2 password hashing, httpOnly session cookies (secure in production), a CSRF header on every change, login rate limiting (5 failures per 15 min), strict security headers, OAuth state signed and tied to the signed-in user, and third-party tokens encrypted at rest. Every query is scoped to the signed-in user.

**Changing race dates:** Settings → Races & profile. Past days and what you logged stay; future days are rebuilt.

**Closing sign-ups:** set `ALLOW_SIGNUP=false` once your group has accounts.

## Development

```bash
# Backend
python -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements-dev.txt
cd backend && alembic upgrade head && uvicorn app.main:app --reload    # http://localhost:8000/api/docs
pytest                                                                   # 32 tests

# Frontend (second terminal)
cd frontend && npm install && npm run dev                                # http://localhost:5173, proxies /api to :8000
```

Database changes: edit `backend/app/models.py`, then `alembic revision --autogenerate -m "what changed"` and `alembic upgrade head`.

## Notes

- Training guidance in the app is general and not medical advice. Listen to your body and check with a doctor about anything that hurts.
- Strava's current API terms limit how long apps may keep Strava data (7 days). This app keeps imported activities as part of each person's training log, and only ever shows people their own data. Read Strava's terms before opening the site to others; if needed, turn Strava off (leave its keys blank) and rely on WHOOP workouts plus manual logging.
- Strava is moving its API to `api-v3.strava.com` on Jan 4, 2027. The app already tries both addresses.
