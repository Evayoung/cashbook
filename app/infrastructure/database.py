"""SQLAlchemy engine, session factory and declarative base."""

from collections.abc import Generator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.config import Settings


class Base(DeclarativeBase):
    """Base class for persisted application models."""


def uses_transaction_pooler(database_url: str) -> bool:
    """Return whether a PostgreSQL URL uses the transaction-pooler port."""
    url = make_url(database_url)
    return url.port == 6543 and url.drivername.startswith("postgresql")


def postgres_connect_args(database_url: str) -> dict[str, object]:
    """Return psycopg options required for Supabase pooler URLs."""
    url = make_url(database_url)
    if not url.drivername.startswith("postgresql"):
        return {}

    options: dict[str, object] = {}
    if uses_transaction_pooler(database_url):
        # Supabase's transaction pooler doesn't preserve server-side prepared
        # statements across backend connections.
        options["prepare_threshold"] = None

    if url.host and ("supabase.co" in url.host or "pooler.supabase.com" in url.host):
        sslmode = str(url.query.get("sslmode", "")).lower()
        if sslmode not in {"require", "verify-ca", "verify-full"}:
            options["sslmode"] = "require"

    return options


def make_engine(settings: Settings) -> Engine:
    kwargs: dict[str, object] = {"pool_pre_ping": True}
    if settings.database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    elif uses_transaction_pooler(settings.database_url):
        # A fresh client connection per checkout avoids retaining sockets across
        # autoscaled instances; connection options also enforce Supabase TLS.
        kwargs["connect_args"] = postgres_connect_args(settings.database_url)
        kwargs["poolclass"] = NullPool
    elif postgres_connect_args(settings.database_url):
        kwargs["connect_args"] = postgres_connect_args(settings.database_url)
    engine = create_engine(settings.database_url, **kwargs)

    if settings.database_url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection: object, _record: object) -> None:
            cursor = connection.cursor()  # type: ignore[attr-defined]
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db(session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    with session_factory() as db:
        yield db
