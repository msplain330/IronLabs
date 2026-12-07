"""Background worker: hourly WHOOP/Strava sync and the Sunday weekly email.

Run as its own process (one instance): python -m app.worker
or inside the web process with RUN_SCHEDULER=true (see main.py).
"""
import logging
import threading
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.base import BaseScheduler
from apscheduler.schedulers.blocking import BlockingScheduler

from . import jobs
from .config import get_settings
from .db import SessionLocal

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("training_hub.worker")

# The in-process timer and POST /api/cron/run can fire together; never run the same job twice at once.
_sync_lock = threading.Lock()
_email_lock = threading.Lock()


def run_sync() -> None:
    if not _sync_lock.acquire(blocking=False):
        log.info("sync skipped: already running")
        return
    try:
        with SessionLocal() as db:
            jobs.sync_all(db)
        log.info("sync complete")
    finally:
        _sync_lock.release()


def run_emails() -> None:
    if not _email_lock.acquire(blocking=False):
        log.info("weekly email check skipped: already running")
        return
    try:
        with SessionLocal() as db:
            n = jobs.send_weekly_emails(db)
        if n:
            log.info("sent %s weekly emails", n)
    finally:
        _email_lock.release()


def run_all() -> None:
    """One pass of every job; used by POST /api/cron/run."""
    run_sync()
    run_emails()


def add_jobs(sched: BaseScheduler) -> None:
    s = get_settings()
    sched.add_job(run_sync, "interval", minutes=s.sync_interval_minutes, id="sync", max_instances=1, coalesce=True,
                  next_run_time=datetime.now(timezone.utc) + timedelta(seconds=30))
    sched.add_job(run_emails, "cron", minute="*/15", id="emails", max_instances=1, coalesce=True)
    log.info("scheduler started: sync every %s min, weekly email check every 15 min", s.sync_interval_minutes)


def main() -> None:
    sched = BlockingScheduler(timezone="UTC")
    add_jobs(sched)
    sched.start()


if __name__ == "__main__":
    main()
