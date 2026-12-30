"""Dead-Letter Queue (DLQ) inspection and replay routes."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_tenant, get_redis
from app.db.models import JobStatus, Tenant
from app.db.session import get_db_session
from app.schemas.dlq import DlqListResponse, DlqReplayBatchRequest, DlqReplayBatchResponse
from app.schemas.job import JobResponse
from app.services.job_service import JobNotFoundError, JobService, JobStateConflictError

router = APIRouter(prefix="/api/v1/dlq", tags=["dlq"])


@router.get("", response_model=DlqListResponse)
async def list_dlq(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    tenant: Tenant = Depends(get_current_tenant),
    session: AsyncSession = Depends(get_db_session),
) -> DlqListResponse:
    """List DEAD jobs in the tenant's Dead-Letter Queue."""
    service = JobService(session)
    items, total = await service.list_jobs(
        tenant_id=tenant.id,
        status=JobStatus.DEAD,
        limit=limit,
        offset=offset,
    )
    return DlqListResponse(
        items=[JobResponse.model_validate(j) for j in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/replay-batch", response_model=DlqReplayBatchResponse)
async def replay_dlq_batch(
    payload: DlqReplayBatchRequest,
    tenant: Tenant = Depends(get_current_tenant),
    session: AsyncSession = Depends(get_db_session),
    redis: Redis = Depends(get_redis),
) -> DlqReplayBatchResponse:
    """Replay multiple DEAD jobs belonging to the authenticated tenant."""
    service = JobService(session, redis=redis)
    replayed, skipped = await service.replay_dlq_batch(tenant.id, payload.job_ids)
    return DlqReplayBatchResponse(
        replayed_count=len(replayed),
        replayed_ids=replayed,
        skipped_ids=skipped,
    )


@router.post("/{job_id}/replay", response_model=JobResponse)
async def replay_dlq_job(
    job_id: uuid.UUID,
    tenant: Tenant = Depends(get_current_tenant),
    session: AsyncSession = Depends(get_db_session),
    redis: Redis = Depends(get_redis),
) -> JobResponse:
    """Reset a single DEAD job back to PENDING for immediate reprocessing."""
    service = JobService(session, redis=redis)
    try:
        job = await service.replay_dlq_job(tenant.id, job_id)
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except JobStateConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return JobResponse.model_validate(job)
