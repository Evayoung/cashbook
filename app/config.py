"""Environment-backed application settings."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import make_url


@dataclass(frozen=True, slots=True)
class Settings:
    app_env: str
    secret_key: str
    database_url: str
    session_max_age_seconds: int
    offline_operation_max_age_days: int = 30

    @property
    def production(self) -> bool:
        return self.app_env.lower() == "production"


def load_settings() -> Settings:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
    secret_key = os.environ.get("SECRET_KEY", "")
    if len(secret_key.encode("utf-8")) < 32:
        raise RuntimeError("SECRET_KEY must be set to at least 32 bytes.")

    raw_database_url = os.environ.get("DATABASE_URL", "")
    if not raw_database_url:
        raise RuntimeError("DATABASE_URL must be set.")
    database_url = make_url(raw_database_url)
    if database_url.drivername in {"postgresql", "postgres", "postgresql+asyncpg"}:
        # This app and Alembic use synchronous SQLAlchemy sessions.
        database_url = database_url.set(drivername="postgresql+psycopg")

    offline_operation_max_age_days = int(os.environ.get("OFFLINE_OPERATION_MAX_AGE_DAYS", "30"))
    if not 1 <= offline_operation_max_age_days <= 365:
        raise RuntimeError("OFFLINE_OPERATION_MAX_AGE_DAYS must be between 1 and 365.")

    return Settings(
        app_env=os.environ.get("APP_ENV", "development"),
        secret_key=secret_key,
        database_url=database_url.render_as_string(hide_password=False),
        session_max_age_seconds=int(os.environ.get("SESSION_MAX_AGE_SECONDS", "28800")),
        offline_operation_max_age_days=offline_operation_max_age_days,
    )
