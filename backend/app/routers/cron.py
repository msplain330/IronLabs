"""Trigger the background jobs from an external scheduler (e.g. a GitHub Actions cron).

Free hosts put idle apps to sleep, so an in-process scheduler can't be relied on.
An hourly POST here wakes the app and runs one pass of the sync and email jobs.
Disabled unless CRON_SECRET is set.
"""
import hmac
import logging

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, status

from .. import worker
from ..config import get_settings

router = APIRouter(prefix="/api/cron", tags=["cron"])
log = logging.getLogger("training_hub.cron")


def _run_once() -> None:
    try:
        worker.run_all()  # each job skips itself if it's already running
    except Exception:
        log.exception("cron run failed")


@router.post("/run", status_code=status.HTTP_202_ACCEPTED)
def run_jobs(background: BackgroundTasks, x_cron_secret: str = Header(default="")):
    secret = get_settings().cron_secret
    if not secret:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    if not hmac.compare_digest(x_cron_secret.encode(), secret.encode()):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Bad cron secret")
    background.add_task(_run_once)
    return {"started": True}
