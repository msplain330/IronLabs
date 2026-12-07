"""Background worker: hourly WHOOP/Strava sync and the Sunday weekly email.

Run as its own process (one instance): python -m app.worker
"""
import logging
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.blocking import BlockingScheduler

from . import jobs
from .config import get_settings
from .db import SessionLocal

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("training_hub.worker")


def run_sync() -> None:
    with SessionLocal() as db:
        jobs.sync_all(db)
    log.info("sync complete")


def run_emails() -> None:
    with SessionLocal() as db:
        n = jobs.send_weekly_emails(db)
    if n:
        log.info("sent %s weekly emails", n)


def main() -> None:
    s = get_settings()
    sched = BlockingScheduler(timezone="UTC")
    sched.add_job(run_sync, "interval", minutes=s.sync_interval_minutes, id="sync", max_instances=1, coalesce=True,
                  next_run_time=datetime.now(timezone.utc) + timedelta(seconds=30))
    sched.add_job(run_emails, "cron", minute="*/15", id="emails", max_instances=1, coalesce=True)
    log.info("worker started: sync every %s min, weekly email check every 15 min", s.sync_interval_minutes)
    sched.start()


if __name__ == "__main__":
    main()
