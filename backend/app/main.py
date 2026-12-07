import logging
from contextlib import asynccontextmanager
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from .config import get_settings
from .db import engine
from . import worker
from .routers import auth, connect, core, cron, records

settings = get_settings()
logging.basicConfig(level=logging.INFO)

if settings.is_production and settings.secret_key in ("", "change-me"):
    raise RuntimeError("Set SECRET_KEY to a long random value before running in production.")



@asynccontextmanager
async def lifespan(_: FastAPI):
    sched = None
    if get_settings().run_scheduler:
        sched = BackgroundScheduler(timezone="UTC")
        worker.add_jobs(sched)
        sched.start()
    yield
    if sched:
        sched.shutdown(wait=False)


app = FastAPI(title=settings.app_name, docs_url=None if settings.is_production else "/api/docs", redoc_url=None,
              lifespan=lifespan)

for r in (auth.router, core.router, records.router, connect.router, cron.router):
    app.include_router(r)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if settings.is_production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if not request.url.path.startswith("/api/docs"):
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
    return response


@app.get("/api/health")
def health():
    with engine.connect() as c:
        c.execute(text("select 1"))
    return {"ok": True}


# ---- serve the built React app ----
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
if STATIC_DIR.exists():
    app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith(("api/", "calendar/")):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        f = STATIC_DIR / path
        if path and f.is_file() and STATIC_DIR in f.resolve().parents:
            return FileResponse(f)
        return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})
