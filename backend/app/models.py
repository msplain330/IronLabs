from datetime import date, datetime, timezone

from sqlalchemy import (Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text,
                        UniqueConstraint, JSON)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    profile: Mapped["Profile"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), index=True)
    ip: Mapped[str] = mapped_column(String(64), default="")
    success: Mapped[bool] = mapped_column(Boolean, default=False)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class Profile(Base):
    __tablename__ = "profiles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    timezone: Mapped[str] = mapped_column(String(64), default="America/Chicago")
    marathon_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    ironman_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    half_time_min: Mapped[float] = mapped_column(Float, default=150)
    tuneup_distance_mi: Mapped[float | None] = mapped_column(Float, nullable=True)
    tuneup_time_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    easy_hr_ceiling: Mapped[int | None] = mapped_column(Integer, nullable=True)
    weekly_email: Mapped[bool] = mapped_column(Boolean, default=True)
    last_weekly_email: Mapped[date | None] = mapped_column(Date, nullable=True)
    calendar_token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    default_shoe_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    next_strength_workout: Mapped[str] = mapped_column(String(1), default="A")

    user: Mapped[User] = relationship(back_populates="profile")


class PlannedSession(Base):
    __tablename__ = "planned_sessions"
    __table_args__ = (Index("ix_planned_user_date", "user_id", "date"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    date: Mapped[date] = mapped_column(Date)
    plan: Mapped[str] = mapped_column(String(16))           # marathon | ironman
    week: Mapped[int] = mapped_column(Integer)
    phase: Mapped[str] = mapped_column(String(32))
    session: Mapped[str] = mapped_column(String(64))
    run_miles: Mapped[float] = mapped_column(Float, default=0)
    swim_yd: Mapped[int] = mapped_column(Integer, default=0)
    bike_min: Mapped[int] = mapped_column(Integer, default=0)
    details: Mapped[str] = mapped_column(Text, default="")
    strength: Mapped[str] = mapped_column(String(64), default="")
    focus: Mapped[str] = mapped_column(Text, default="")     # weekly focus (Ironman)


class Shoe(Base):
    __tablename__ = "shoes"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    model: Mapped[str] = mapped_column(String(120), default="")
    started_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    start_miles: Mapped[float] = mapped_column(Float, default=0)
    retire_at: Mapped[float] = mapped_column(Float, default=400)
    retired: Mapped[bool] = mapped_column(Boolean, default=False)
    strava_gear_id: Mapped[str | None] = mapped_column(String(40), nullable=True)


class Activity(Base):
    __tablename__ = "activities"
    __table_args__ = (
        Index("ix_activity_user_date", "user_id", "date"),
        UniqueConstraint("user_id", "source", "source_id", name="uq_activity_source"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    date: Mapped[date] = mapped_column(Date)
    sport: Mapped[str] = mapped_column(String(20))          # Run, Bike, Swim, Strength, Cross-train, Rest
    workout_type: Mapped[str] = mapped_column(String(32), default="")
    distance_mi: Mapped[float | None] = mapped_column(Float, nullable=True)
    duration_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    shoe_id: Mapped[int | None] = mapped_column(ForeignKey("shoes.id", ondelete="SET NULL"), nullable=True)
    rpe: Mapped[int | None] = mapped_column(Integer, nullable=True)
    avg_hr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    legs: Mapped[int | None] = mapped_column(Integer, nullable=True)
    whoop_strain: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(16), default="manual")   # manual | strava | whoop | import
    source_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    whoop_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StrengthSet(Base):
    __tablename__ = "strength_sets"
    __table_args__ = (Index("ix_strength_user_date", "user_id", "date"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    date: Mapped[date] = mapped_column(Date)
    workout: Mapped[str] = mapped_column(String(1))
    exercise: Mapped[str] = mapped_column(String(120))
    weight_lb: Mapped[float | None] = mapped_column(Float, nullable=True)
    sets: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reps: Mapped[str] = mapped_column(String(40), default="")
    notes: Mapped[str] = mapped_column(Text, default="")


class BikePart(Base):
    __tablename__ = "bike_parts"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    component: Mapped[str] = mapped_column(String(80))
    model: Mapped[str] = mapped_column(String(120), default="")
    installed_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    start_miles: Mapped[float] = mapped_column(Float, default=0)
    replace_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    replace_by: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")


class FuelingEntry(Base):
    __tablename__ = "fueling_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    date: Mapped[date] = mapped_column(Date)
    session: Mapped[str] = mapped_column(String(40), default="Long run")
    distance_mi: Mapped[float | None] = mapped_column(Float, nullable=True)
    duration_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    pre_food: Mapped[str] = mapped_column(Text, default="")
    carbs_g: Mapped[float | None] = mapped_column(Float, nullable=True)
    fluids_oz: Mapped[float | None] = mapped_column(Float, nullable=True)
    sodium_mg: Mapped[float | None] = mapped_column(Float, nullable=True)
    products: Mapped[str] = mapped_column(Text, default="")
    stomach: Mapped[int | None] = mapped_column(Integer, nullable=True)
    energy: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")


class RecoveryDay(Base):
    __tablename__ = "recovery_days"
    __table_args__ = (UniqueConstraint("user_id", "date", name="uq_recovery_user_date"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    date: Mapped[date] = mapped_column(Date)
    recovery: Mapped[float | None] = mapped_column(Float, nullable=True)
    hrv: Mapped[float | None] = mapped_column(Float, nullable=True)
    resting_hr: Mapped[float | None] = mapped_column(Float, nullable=True)
    sleep_performance: Mapped[float | None] = mapped_column(Float, nullable=True)
    sleep_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    sleep_need_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    strain: Mapped[float | None] = mapped_column(Float, nullable=True)
    respiratory_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    spo2: Mapped[float | None] = mapped_column(Float, nullable=True)
    skin_temp_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(16), default="manual")


class Connection(Base):
    __tablename__ = "connections"
    __table_args__ = (UniqueConstraint("user_id", "provider", name="uq_connection_user_provider"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(16))         # whoop | strava
    access_token: Mapped[str] = mapped_column(Text)          # encrypted
    refresh_token: Mapped[str] = mapped_column(Text)         # encrypted
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    external_id: Mapped[str] = mapped_column(String(64), default="")
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
