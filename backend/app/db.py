from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


def _normalize(url: str) -> str:
    # Render/Heroku style URLs -> SQLAlchemy psycopg 3 driver
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


DATABASE_URL = _normalize(get_settings().database_url)
_is_sqlite = DATABASE_URL.startswith("sqlite")


def engine_kwargs(url: str) -> dict:
    if url.startswith("sqlite"):
        return {"pool_pre_ping": True, "connect_args": {"check_same_thread": False}}
    # Hosted Postgres (Neon, Supabase, Render) often sits behind PgBouncer in transaction mode,
    # which breaks psycopg's automatic server-side prepared statements.
    return {"pool_pre_ping": True, "pool_recycle": 300, "connect_args": {"prepare_threshold": None}}


engine = create_engine(DATABASE_URL, **engine_kwargs(DATABASE_URL))

if _is_sqlite:
    @event.listens_for(engine, "connect")
    def _sqlite_fk(dbapi_conn, _):  # enforce foreign keys in SQLite
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
