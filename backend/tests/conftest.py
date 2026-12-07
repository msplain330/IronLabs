import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp()
# Set TEST_DATABASE_URL to run the suite against Postgres; the tables are dropped and recreated per test.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp}/test.db"
os.environ["SECRET_KEY"] = "test-secret-key-0123456789abcdef"
os.environ["BASE_URL"] = "https://hub.example.com"
os.environ["WHOOP_CLIENT_ID"] = "wid"
os.environ["WHOOP_CLIENT_SECRET"] = "wsecret"
os.environ["STRAVA_CLIENT_ID"] = "sid"
os.environ["STRAVA_CLIENT_SECRET"] = "ssecret"
os.environ["SMTP_HOST"] = "smtp.example.com"
os.environ["SMTP_FROM"] = "hub@example.com"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

H = {"X-Requested-With": "TrainingHub"}


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def client():
    return TestClient(app, base_url="https://hub.example.com")


def register(client, email="micah@example.com", pw="correct horse battery"):
    r = client.post("/api/auth/register", json={"email": email, "password": pw, "name": "Micah"}, headers=H)
    assert r.status_code == 200, r.text
    return r.json()
