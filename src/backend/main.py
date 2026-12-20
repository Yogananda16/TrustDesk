"""TrustDesk backend entry point.

`create_app()` builds a fresh FastAPI app each time it is called. Tests can
build their own app with their own settings instead of sharing global state.
"""

from fastapi import FastAPI

from backend.api import health, whoami
from backend.core.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title=settings.app_name, version="0.1.0")
    app.state.settings = settings
    app.include_router(health.router)
    app.include_router(whoami.router)
    return app


app = create_app()
