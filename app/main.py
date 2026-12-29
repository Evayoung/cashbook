"""Application composition root."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, status
from fastapi.responses import FileResponse
from faststrap import add_bootstrap, mount_assets
from sqlalchemy import text
from starlette.middleware.sessions import SessionMiddleware

import app.domain.models  # noqa: F401 - register models with SQLAlchemy metadata.
from app.api.v1 import build_api_router
from app.config import load_settings
from app.infrastructure.database import make_engine, make_session_factory
from app.presentation.ui import build_ui


def create_app(settings_override=None):
    settings = settings_override or load_settings()
    engine = make_engine(settings)
    session_factory = make_session_factory(engine)

    @asynccontextmanager
    async def lifespan(_api: FastAPI):
        try:
            yield
        finally:
            engine.dispose()

    api = FastAPI(
        title="JHONREAL CASHBOOK API",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    api.state.settings = settings
    api.state.engine = engine
    api.state.session_factory = session_factory
    api.add_middleware(
        SessionMiddleware,
        secret_key=settings.secret_key,
        max_age=settings.session_max_age_seconds,
        same_site="lax",
        https_only=settings.production,
        session_cookie="jhonreal_session",
    )

    @api.get("/health/live", include_in_schema=False)
    def liveness() -> dict[str, str]:
        return {"status": "ok"}

    @api.get("/health/ready", include_in_schema=False)
    def readiness() -> dict[str, str]:
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database is not ready.",
            ) from exc
        return {"status": "ok"}

    api.include_router(build_api_router(session_factory, settings))

    @api.get("/sw.js", include_in_schema=False)
    def service_worker():
        return FileResponse(
            Path(__file__).resolve().parent.parent / "assets" / "sw.js",
            media_type="text/javascript",
            headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
        )

    ui = build_ui(session_factory, settings)
    add_bootstrap(ui, mode="auto")
    mount_assets(ui, "assets", base_dir=Path(__file__).resolve().parent.parent)
    api.state.ui = ui
    api.mount("/", ui)
    return api


app = create_app()
ui = app.state.ui
