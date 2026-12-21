"""TrustDesk backend entry point.

`create_app()` builds a fresh FastAPI app each time it is called. Tests can
build their own app with their own settings instead of sharing global state.
"""

from fastapi import FastAPI
from sqlalchemy import Engine

from backend.api import ask, dedupe, health, tools, whoami
from backend.core.config import Settings, get_settings
from backend.db.session import create_db_engine


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title=settings.app_name, version="0.1.0")
    app.state.settings = settings
    # No database URL is allowed: /health and /auth/whoami still work, and the
    # endpoints that need data answer 503 instead of failing at startup.
    if engine is None and settings.database_url:
        engine = create_db_engine(settings.database_url, pool_pre_ping=True)
    app.state.engine = engine
    app.include_router(health.router)
    app.include_router(whoami.router)
    app.include_router(tools.router)
    app.include_router(ask.router)
    app.include_router(dedupe.router)
    return app


app = create_app()
