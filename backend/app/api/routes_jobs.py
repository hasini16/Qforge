"""Job submission, inspection, cancellation, and attempt history routes."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import enforce_rate_limit, get_current_tenant, get_redis
from app.core.ssrf import UnsafeWebhookURLError
from app.db.models import JobStatus, Tenant
from app.db.session import get_db_session
from app.schemas.job import (
    JobAttemptResponse,
    JobCreateRequest,
    JobListResponse,
    JobResponse,
)
from app.services.job_service import JobNotFoundError, JobService, JobStateConflictError

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])


@router.post("", response_model=JobResponse)
async def submit_job(
    payload: JobCreateRequest,
    response: Response,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    tenant: Tenant = Depends(enforce_rate_limit),
    session: AsyncSession = Depends(get_db_session),
    redis: Redis = Depends(get_redis),
) -> JobResponse:
    """Submit an immediate, delayed, or prioritized webhook job idempotently.

    Returns HTTP ``201 Created`` for new jobs and ``200 OK`` for duplicate
    submissions sharing the same ``Idempotency-Key`` within the tenant.
    """
    service = JobService(session, redis=redis)
    try:
        job, created = await service.enqueue_job(
            tenant_id=tenant.id,
            req=payload,
            header_idempotency_key=idempotency_key,
        )
    except UnsafeWebhookURLError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return JobResponse.model_validate(job)


@router.get("", response_model=JobListResponse)
async def list_jobs(
    status_filter: JobStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    tenant: Tenant = Depends(get_current_tenant),
    session: AsyncSession = Depends(get_db_session),
) -> JobListResponse:
    """List jobs belonging to the authenticated tenant."""
    service = JobService(session)
    items, total = await service.list_jobs(
        tenant_id=tenant.id,
        status=status_filter,
        limit=limit,
        offset=offset,
    )
    return JobListResponse(
        items=[JobResponse.model_validate(j) for j in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(
    job_id: uuid.UUID,
    tenant: Tenant = Depends(get_current_tenant),
    session: AsyncSession = Depends(get_db_session),
) -> JobResponse:
    """Fetch a single job scoped to the authenticated tenant."""
    service = JobService(session)
    try:
        job = await service.get_job(tenant.id, job_id)
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return JobResponse.model_validate(job)


@router.get("/{job_id}/attempts", response_model=list[JobAttemptResponse])
async def get_job_attempts(
    job_id: uuid.UUID,
    tenant: Tenant = Depends(get_current_tenant),
    session: AsyncSession = Depends(get_db_session),
) -> list[JobAttemptResponse]:
    """Return chronological delivery attempts for a tenant-owned job."""
    service = JobService(session)
    try:
        attempts = await service.list_attempts(tenant.id, job_id)
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return [JobAttemptResponse.model_validate(a) for a in attempts]


@router.post("/{job_id}/cancel", response_model=JobResponse)
async def cancel_job(
    job_id: uuid.UUID,
    tenant: Tenant = Depends(get_current_tenant),
    session: AsyncSession = Depends(get_db_session),
) -> JobResponse:
    """Cancel a job while it is still PENDING."""
    service = JobService(session)
    try:
        job = await service.cancel_job(tenant.id, job_id)
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except JobStateConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return JobResponse.model_validate(job)
