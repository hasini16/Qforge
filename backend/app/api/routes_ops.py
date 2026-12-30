"""Operational dashboard routes for queue stats and circuit breaker state."""

from fastapi import APIRouter, Depends
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_tenant, get_redis
from app.config import get_settings
from app.core.circuit_breaker import RedisCircuitBreaker
from app.db.models import Tenant
from app.db.session import get_db_session
from app.schemas.job import CircuitStatusResponse, QueueStatsResponse
from app.services.job_service import JobService

router = APIRouter(prefix="/api/v1/ops", tags=["ops"])


@router.get("/stats", response_model=QueueStatsResponse)
async def get_queue_stats(
    tenant: Tenant = Depends(get_current_tenant),
    session: AsyncSession = Depends(get_db_session),
) -> QueueStatsResponse:
    """Return aggregated job counts by lifecycle status for the tenant."""
    service = JobService(session)
    return await service.get_stats(tenant.id)


@router.get("/circuits", response_model=list[CircuitStatusResponse])
async def list_circuits(
    _: Tenant = Depends(get_current_tenant),
    redis: Redis = Depends(get_redis),
) -> list[CircuitStatusResponse]:
    """Return current per-host circuit breaker states stored in Redis."""
    settings = get_settings()
    cb = RedisCircuitBreaker(
        redis=redis,
        failure_threshold=settings.CB_FAILURE_THRESHOLD,
        recovery_timeout_sec=settings.CB_RECOVERY_TIMEOUT_SEC,
    )
    snapshots = await cb.list_all()
    return [
        CircuitStatusResponse(
            host=s.host,
            state=s.state.value,
            failure_count=s.failure_count,
            opened_at=s.opened_at,
            recovery_timeout_sec=s.recovery_timeout_sec,
        )
        for s in snapshots
    ]
