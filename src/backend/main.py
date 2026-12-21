"""TrustDesk backend entry point.

`create_app()` builds a fresh FastAPI app each time it is called. Tests can
build their own app with their own settings instead of sharing global state.
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import Engine

from backend.api import ask, dedupe, dev_login, health, office, tools, whoami
from backend.core.config import Settings, get_settings
from backend.core.rate_limit import RateLimiter
from backend.db.session import create_db_engine

STATIC_DIR = Path(__file__).parent / "web" / "static"


class PageFiles(StaticFiles):
    """Static files that the browser must check again before reusing.

    Without a Cache-Control header, browsers guess how long a file stays fresh and
    can keep showing an old stylesheet next to new HTML after an upgrade. `no-cache`
    still lets them reuse a file, but only after the server confirms it is unchanged.
    """

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title=settings.app_name, version="0.1.0")
    app.state.settings = settings
    # No database URL is allowed: /health and /auth/whoami still work, and the
    # endpoints that need data answer 503 instead of failing at startup.
    if engine is None and settings.database_url:
        engine = create_db_engine(settings.database_url, pool_pre_ping=True)
    app.state.engine = engine
    # Per visitor address, in memory (decision 0028).
    app.state.sign_in_limiter = RateLimiter(settings.sign_in_attempts_per_15_min, 15 * 60)
    app.state.ask_limiter = RateLimiter(settings.ask_per_minute, 60)
    app.include_router(health.router)
    app.include_router(whoami.router)
    app.include_router(tools.router)
    app.include_router(ask.router)
    app.include_router(dedupe.router)
    app.include_router(office.router)
    app.include_router(dev_login.router)
    # The pages are plain files; every page calls the same API as any other client.
    app.mount("/app", PageFiles(directory=STATIC_DIR, html=True), name="web")
    return app


app = create_app()
