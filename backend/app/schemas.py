from datetime import date
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

Sport = Literal["Run", "Bike", "Swim", "Strength", "Cross-train", "Rest"]


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)
    name: str = Field(default="", max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=200)


class ProfileIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    timezone: str | None = None
    marathon_date: date | None = None
    ironman_date: date | None = None
    half_time_min: float | None = Field(default=None, gt=30, lt=600)
    tuneup_distance_mi: float | None = Field(default=None, ge=0, lt=100)
    tuneup_time_min: float | None = Field(default=None, ge=0, lt=1500)
    easy_hr_ceiling: int | None = Field(default=None, ge=0, le=230)
    weekly_email: bool | None = None
    default_shoe_id: int | None = None

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v):
        if v is None:
            return v
        from zoneinfo import ZoneInfo
        try:
            ZoneInfo(v)
        except Exception as e:
            raise ValueError("Unknown time zone") from e
        return v


class ActivityIn(BaseModel):
    date: date
    sport: Sport
    workout_type: str = Field(default="", max_length=32)
    distance_mi: float | None = Field(default=None, ge=0, lt=1000)
    duration_min: float | None = Field(default=None, ge=0, lt=2000)
    shoe_id: int | None = None
    rpe: int | None = Field(default=None, ge=1, le=10)
    avg_hr: int | None = Field(default=None, ge=30, le=230)
    legs: int | None = Field(default=None, ge=1, le=5)
    notes: str = Field(default="", max_length=2000)


class PlannedRunIn(BaseModel):
    distance_mi: float | None = Field(default=None, gt=0, lt=200)
    duration_min: float | None = Field(default=None, ge=0, lt=2000)
    shoe_id: int | None = None
    rpe: int | None = Field(default=None, ge=1, le=10)
    avg_hr: int | None = Field(default=None, ge=30, le=230)
    legs: int | None = Field(default=None, ge=1, le=5)
    notes: str = Field(default="", max_length=2000)


class StrengthExerciseIn(BaseModel):
    exercise: str = Field(max_length=120)
    weight_lb: float | None = Field(default=None, ge=0, lt=2000)
    sets: int | None = Field(default=None, ge=0, le=20)
    reps: str = Field(default="", max_length=40)
    notes: str = Field(default="", max_length=500)


class StrengthSessionIn(BaseModel):
    date: date
    workout: Literal["A", "B"]
    duration_min: float | None = Field(default=None, ge=0, lt=600)
    exercises: list[StrengthExerciseIn] = Field(min_length=1, max_length=30)


class ShoeIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    model: str = Field(default="", max_length=120)
    started_on: date | None = None
    start_miles: float = Field(default=0, ge=0, lt=5000)
    retire_at: float = Field(default=400, gt=0, lt=5000)
    retired: bool = False


class BikePartIn(BaseModel):
    component: str = Field(min_length=1, max_length=80)
    model: str = Field(default="", max_length=120)
    installed_on: date | None = None
    start_miles: float = Field(default=0, ge=0, lt=100000)
    replace_at: float | None = Field(default=None, gt=0, lt=100000)
    replace_by: date | None = None
    notes: str = Field(default="", max_length=500)


class FuelingIn(BaseModel):
    date: date
    session: str = Field(default="Long run", max_length=40)
    distance_mi: float | None = Field(default=None, ge=0, lt=200)
    duration_min: float | None = Field(default=None, ge=0, lt=2000)
    pre_food: str = Field(default="", max_length=500)
    carbs_g: float | None = Field(default=None, ge=0, lt=5000)
    fluids_oz: float | None = Field(default=None, ge=0, lt=1000)
    sodium_mg: float | None = Field(default=None, ge=0, lt=50000)
    products: str = Field(default="", max_length=500)
    stomach: int | None = Field(default=None, ge=1, le=5)
    energy: int | None = Field(default=None, ge=1, le=5)
    notes: str = Field(default="", max_length=1000)


class RecoveryIn(BaseModel):
    date: date
    recovery: float | None = Field(default=None, ge=0, le=100)
    hrv: float | None = Field(default=None, ge=0, lt=500)
    resting_hr: float | None = Field(default=None, ge=20, lt=200)
    sleep_performance: float | None = Field(default=None, ge=0, le=100)
    sleep_hours: float | None = Field(default=None, ge=0, le=24)
    sleep_need_hours: float | None = Field(default=None, ge=0, le=24)
    strain: float | None = Field(default=None, ge=0, le=21)
    respiratory_rate: float | None = Field(default=None, ge=0, lt=60)
    spo2: float | None = Field(default=None, ge=0, le=100)
    skin_temp_c: float | None = Field(default=None, ge=20, le=45)
