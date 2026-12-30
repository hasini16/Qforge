"""Health check and Prometheus metrics endpoints."""

from fastapi import APIRouter, Request, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.db.session import check_db_health

router = APIRouter(tags=["health"])


@router.get("/health/live", summary="Liveness probe")
async def health_live() -> dict[str, str]:
    """Return 200 OK if the API process is alive."""
    return {"status": "alive"}


@router.get("/health/ready", summary="Readiness probe")
async def health_ready(request: Request, response: Response) -> dict[str, str]:
    """Verify PostgreSQL and Redis connectivity before accepting traffic."""
    db_ok = await check_db_health()
    redis_ok = False
    try:
        pong = await request.app.state.redis.ping()
        redis_ok = bool(pong)
    except Exception:
        redis_ok = False

    if not (db_ok and redis_ok):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "unready",
            "database": "ok" if db_ok else "error",
            "redis": "ok" if redis_ok else "error",
        }

    return {"status": "ready", "database": "ok", "redis": "ok"}


@router.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    """Expose Prometheus metrics in text exposition format."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
