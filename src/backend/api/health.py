"""Health check: tells callers (a developer, CI, later a load balancer) the app is up."""

from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
