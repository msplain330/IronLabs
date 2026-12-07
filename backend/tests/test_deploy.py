"""Hosting support: scheduled-job endpoint, Render URL fallback, Postgres pooler settings."""
import pytest

from app import worker
from app.config import Settings, get_settings
from app.db import engine_kwargs

SECRET = "cron-secret-for-tests-0123456789"


@pytest.fixture
def cron_enabled(monkeypatch):
    monkeypatch.setenv("CRON_SECRET", SECRET)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def ran(monkeypatch):
    calls = []
    monkeypatch.setattr(worker, "run_all", lambda: calls.append("run"))
    return calls


# ---------------- /api/cron/run ----------------
def test_cron_is_disabled_without_a_secret(client, ran):
    r = client.post("/api/cron/run", headers={"X-Cron-Secret": "anything"})
    assert r.status_code == 404
    assert ran == []


def test_cron_rejects_a_wrong_or_missing_secret(client, cron_enabled, ran):
    assert client.post("/api/cron/run", headers={"X-Cron-Secret": "wrong"}).status_code == 403
    assert client.post("/api/cron/run").status_code == 403
    assert ran == []


def test_cron_runs_sync_and_email_jobs_with_the_right_secret(client, cron_enabled, ran):
    r = client.post("/api/cron/run", headers={"X-Cron-Secret": SECRET})
    assert r.status_code == 202
    assert r.json() == {"started": True}
    assert ran == ["run"]  # TestClient runs background tasks before returning


def test_cron_get_does_not_run_jobs(client, cron_enabled, ran):
    # 405 from the router, or 404 from the SPA catch-all when the built frontend is present
    assert client.get("/api/cron/run", headers={"X-Cron-Secret": SECRET}).status_code in (404, 405)
    assert ran == []


# ---------------- BASE_URL on Render ----------------
def test_base_url_falls_back_to_render_external_url(monkeypatch):
    monkeypatch.delenv("BASE_URL", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://ironlabs.onrender.com")
    assert Settings(_env_file=None).base_url == "https://ironlabs.onrender.com"


def test_explicit_base_url_wins_over_render_url(monkeypatch):
    monkeypatch.setenv("BASE_URL", "https://train.example.com")
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://ironlabs.onrender.com")
    assert Settings(_env_file=None).base_url == "https://train.example.com"


# ---------------- database engine ----------------
def test_postgres_disables_prepared_statements_for_poolers():
    kw = engine_kwargs("postgresql+psycopg://u:p@ep-x-pooler.us-east-2.aws.neon.tech/db?sslmode=require")
    assert kw["connect_args"] == {"prepare_threshold": None}
    assert kw["pool_pre_ping"] is True


def test_sqlite_keeps_thread_check_off():
    assert engine_kwargs("sqlite:///./x.db")["connect_args"] == {"check_same_thread": False}


# ---------------- job overlap ----------------
def test_sync_is_skipped_while_another_sync_is_running(monkeypatch):
    calls = []
    monkeypatch.setattr(worker.jobs, "sync_all", lambda db: calls.append("sync"))
    with worker._sync_lock:            # e.g. the in-app timer is mid-run
        worker.run_sync()              # e.g. the hourly GitHub trigger arrives
    assert calls == []
    worker.run_sync()
    assert calls == ["sync"]


def test_emails_are_skipped_while_another_email_run_is_active(monkeypatch):
    calls = []
    monkeypatch.setattr(worker.jobs, "send_weekly_emails", lambda db: calls.append("email") or 0)
    with worker._email_lock:
        worker.run_emails()
    assert calls == []
