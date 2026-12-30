"""Business logic for job submission, cancellation, querying, and DLQ replay."""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.metrics import DLQ_TOTAL, JOBS_ENQUEUED_TOTAL
from app.core.ssrf import validate_webhook_url
from app.db.models import Job, JobAttempt, JobStatus
from app.repositories.job_repo import JobRepository
from app.schemas.job import JobCreateRequest, QueueStatsResponse

logger = logging.getLogger(__name__)


class JobNotFoundError(LookupError):
    """Raised when a job does not exist for the authenticated tenant."""


class JobStateConflictError(ValueError):
    """Raised when an operation is invalid for the job's current state."""


class JobService:
    """Coordinates job persistence, SSRF checks, metrics, and worker wake-up signals."""

    def __init__(self, session: AsyncSession, redis: Redis | None = None) -> None:
        self._repo = JobRepository(session)
        self._redis = redis
        self._settings = get_settings()

    async def _publish_wakeup(self) -> None:
        """Best-effort Redis Pub/Sub wake-up signal so idle workers claim immediately."""
        if self._redis is None:
            return
        try:
            await self._redis.publish(self._settings.REDIS_WAKEUP_CHANNEL, "1")
        except Exception:
            logger.warning("Failed to publish Redis wake-up signal; workers will fall back to polling.")

    async def enqueue_job(
        self,
        tenant_id: uuid.UUID,
        req: JobCreateRequest,
        header_idempotency_key: str | None = None,
    ) -> tuple[Job, bool]:
        """Validate, persist idempotently, emit metrics, and wake workers."""
        validate_webhook_url(
            req.target_url,
            allow_private=self._settings.ALLOW_PRIVATE_WEBHOOK_TARGETS,
        )

        idempotency_key = (header_idempotency_key or req.idempotency_key or "").strip()
        if not idempotency_key:
            raise ValueError(
                "An idempotency key is required via 'Idempotency-Key' header or 'idempotency_key' body field."
            )

        now = datetime.now(timezone.utc)
        if req.run_at is not None:
            scheduled_at = req.run_at if req.run_at.tzinfo else req.run_at.replace(tzinfo=timezone.utc)
        elif req.delay_seconds is not None:
            scheduled_at = now + timedelta(seconds=req.delay_seconds)
        else:
            scheduled_at = now

        job, created = await self._repo.create_idempotent(
            tenant_id=tenant_id,
            idempotency_key=idempotency_key,
            target_url=req.target_url,
            http_method=req.http_method,
            payload=req.payload,
            headers=req.headers,
            priority=req.priority,
            max_attempts=req.max_attempts,
            scheduled_at=scheduled_at,
        )

        if created:
            JOBS_ENQUEUED_TOTAL.labels(tenant_id=str(tenant_id), priority=str(req.priority)).inc()
            if scheduled_at <= now + timedelta(seconds=1):
                await self._publish_wakeup()

        return job, created

    async def get_job(self, tenant_id: uuid.UUID, job_id: uuid.UUID) -> Job:
        """Fetch a tenant-scoped job or raise JobNotFoundError."""
        job = await self._repo.get_by_id(tenant_id, job_id)
        if job is None:
            raise JobNotFoundError(f"Job {job_id} not found.")
        return job

    async def list_jobs(
        self,
        tenant_id: uuid.UUID,
        status: JobStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Job], int]:
        """List paginated jobs for a tenant."""
        return await self._repo.list_jobs(tenant_id, status=status, limit=limit, offset=offset)

    async def list_attempts(self, tenant_id: uuid.UUID, job_id: uuid.UUID) -> list[JobAttempt]:
        """Return attempt audit logs after confirming job ownership."""
        await self.get_job(tenant_id, job_id)
        return await self._repo.list_attempts(tenant_id, job_id)

    async def cancel_job(self, tenant_id: uuid.UUID, job_id: uuid.UUID) -> Job:
        """Cancel a PENDING job; raise conflict error if already claimed or finished."""
        existing = await self.get_job(tenant_id, job_id)
        if existing.status != JobStatus.PENDING:
            raise JobStateConflictError(
                f"Only PENDING jobs can be cancelled (current status: {existing.status.value})."
            )
        cancelled = await self._repo.cancel_pending_job(tenant_id, job_id)
        if cancelled is None:
            raise JobStateConflictError("Job could not be cancelled because its status changed.")
        return cancelled

    async def replay_dlq_job(self, tenant_id: uuid.UUID, job_id: uuid.UUID) -> Job:
        """Replay a single DEAD job from the DLQ."""
        existing = await self.get_job(tenant_id, job_id)
        if existing.status != JobStatus.DEAD:
            raise JobStateConflictError(
                f"Only DEAD jobs can be replayed (current status: {existing.status.value})."
            )
        replayed = await self._repo.replay_dlq_job(tenant_id, job_id)
        if replayed is None:
            raise JobStateConflictError("Job state changed before replay could complete.")
        await self._publish_wakeup()
        DLQ_TOTAL.set(await self._repo.count_global_dlq())
        return replayed

    async def replay_dlq_batch(
        self, tenant_id: uuid.UUID, job_ids: list[uuid.UUID]
    ) -> tuple[list[uuid.UUID], list[uuid.UUID]]:
        """Replay multiple DEAD jobs atomically."""
        replayed, skipped = await self._repo.replay_dlq_batch(tenant_id, job_ids)
        if replayed:
            await self._publish_wakeup()
            DLQ_TOTAL.set(await self._repo.count_global_dlq())
        return replayed, skipped

    async def get_stats(self, tenant_id: uuid.UUID) -> QueueStatsResponse:
        """Return aggregated status counts for the tenant."""
        counts = await self._repo.count_by_status(tenant_id)
        return QueueStatsResponse(
            pending=counts[JobStatus.PENDING.value],
            processing=counts[JobStatus.PROCESSING.value],
            succeeded=counts[JobStatus.SUCCEEDED.value],
            dead=counts[JobStatus.DEAD.value],
            cancelled=counts[JobStatus.CANCELLED.value],
            total=sum(counts.values()),
        )
