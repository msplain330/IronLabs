from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Core
    app_name: str = "Training Hub"
    base_url: str = "http://localhost:8000"          # public URL, used for OAuth redirects, emails, calendar links
    database_url: str = "sqlite:///./training_hub.db"
    secret_key: str = "change-me"                     # signs OAuth state; 32+ random chars in production
    encryption_key: str = ""                          # Fernet key for stored OAuth tokens (see README)
    environment: str = "development"                  # "production" turns on secure cookies
    allow_signup: bool = True                         # set false to close registration
    session_days: int = 30

    # WHOOP (one developer app for all users)
    whoop_client_id: str = ""
    whoop_client_secret: str = ""

    # Strava (one API app for all users)
    strava_client_id: str = ""
    strava_client_secret: str = ""

    # Email (SMTP) for the weekly summary
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True

    # Worker
    sync_interval_minutes: int = 60
    run_scheduler: bool = False                       # run the sync/email scheduler inside the web process
    cron_secret: str = ""                             # enables POST /api/cron/run for an external scheduler

    # Set automatically by Render; used when BASE_URL isn't given
    render_external_url: str = ""

    @model_validator(mode="after")
    def _default_base_url(self) -> "Settings":
        if "base_url" not in self.model_fields_set and self.render_external_url:
            self.base_url = self.render_external_url.rstrip("/")
        return self

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def whoop_enabled(self) -> bool:
        return bool(self.whoop_client_id and self.whoop_client_secret)

    @property
    def strava_enabled(self) -> bool:
        return bool(self.strava_client_id and self.strava_client_secret)

    @property
    def email_enabled(self) -> bool:
        return bool(self.smtp_host and self.smtp_from)


@lru_cache
def get_settings() -> Settings:
    return Settings()
