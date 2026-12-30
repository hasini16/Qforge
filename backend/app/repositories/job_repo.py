"""Database repository for Job, JobAttempt, and CircuitEvent operations."""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import CircuitEvent, Job, JobAttempt, JobStatus, Tenant


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class JobRepository:
    """SQL repository implementing idempotent enqueue, SKIP LOCKED claims, and lease recovery."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_idempotent(
        self,
        *,
        tenant_id: uuid.UUID,
        idempotency_key: str,
        target_url: str,
        http_method: str,
        payload: dict[str, Any],
        headers: dict[str, str],
        priority: int,
        max_attempts: int,
        scheduled_at: datetime,
    ) -> tuple[Job, bool]:
        """Insert a job or return the existing row on ``(tenant_id, idempotency_key)`` conflict.

        Uses PostgreSQL ``INSERT ... ON CONFLICT DO NOTHING`` so concurrent duplicate
        submissions never race or raise uncaught integrity errors.
        Returns ``(job, created)`` where ``created=False`` indicates a duplicate.
        """
        now = _utc_now()
        job_id = uuid.uuid4()
        stmt = (
            pg_insert(Job)
            .values(
                id=job_id,
                tenant_id=tenant_id,
                idempotency_key=idempotency_key,
                target_url=target_url,
                http_method=http_method,
                payload=payload,
                headers=headers,
                status=JobStatus.PENDING,
                priority=priority,
                max_attempts=max_attempts,
                attempt_count=0,
                scheduled_at=scheduled_at,
                created_at=now,
                updated_at=now,
            )
            .on_conflict_do_nothing(constraint="uq_jobs_tenant_idempotency")
            .returning(Job.id)
        )
        result = await self._session.execute(stmt)
        inserted_id = result.scalar_one_or_none()
        await self._session.commit()

        if inserted_id is not None:
            job = await self.get_by_id(tenant_id, inserted_id)
            assert job is not None
            return job, True

        existing = await self.get_by_idempotency_key(tenant_id, idempotency_key)
        assert existing is not None
        return existing, False

    async def get_by_id(self, tenant_id: uuid.UUID, job_id: uuid.UUID) -> Job | None:
        """Fetch a single job scoped strictly to ``tenant_id``."""
        stmt = select(Job).where(Job.id == job_id, Job.tenant_id == tenant_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_with_tenant(self, job_id: uuid.UUID) -> tuple[Job, Tenant] | None:
        """Fetch a job alongside its owning tenant (used by workers)."""
        stmt = select(Job, Tenant).join(Tenant, Job.tenant_id == Tenant.id).where(Job.id == job_id)
        result = await self._session.execute(stmt)
        row = result.first()
        if row is None:
            return None
        return row[0], row[1]

    async def get_by_idempotency_key(self, tenant_id: uuid.UUID, key: str) -> Job | None:
        """Fetch an existing job by tenant and idempotency key."""
        stmt = select(Job).where(Job.tenant_id == tenant_id, Job.idempotency_key == key)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_jobs(
        self,
        tenant_id: uuid.UUID,
        *,
        status: JobStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Job], int]:
        """List jobs for a tenant with optional status filter and pagination."""
        base = select(Job).where(Job.tenant_id == tenant_id)
        count_stmt = select(func.count(Job.id)).where(Job.tenant_id == tenant_id)
        if status is not None:
            base = base.where(Job.status == status)
            count_stmt = count_stmt.where(Job.status == status)

        total = int((await self._session.execute(count_stmt)).scalar_one())
        items_stmt = base.order_by(Job.created_at.desc()).limit(limit).offset(offset)
        items = list((await self._session.execute(items_stmt)).scalars().all())
        return items, total

    async def list_attempts(self, tenant_id: uuid.UUID, job_id: uuid.UUID) -> list[JobAttempt]:
        """Return chronological attempt history for a tenant-owned job."""
        stmt = (
            select(JobAttempt)
            .join(Job, JobAttempt.job_id == Job.id)
            .where(Job.tenant_id == tenant_id, JobAttempt.job_id == job_id)
            .order_by(JobAttempt.attempt_number.asc())
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def cancel_pending_job(self, tenant_id: uuid.UUID, job_id: uuid.UUID) -> Job | None:
        """Cancel a job atomically only if it is currently PENDING."""
        now = _utc_now()
        stmt = (
            update(Job)
            .where(
                Job.id == job_id,
                Job.tenant_id == tenant_id,
                Job.status == JobStatus.PENDING,
            )
            .values(status=JobStatus.CANCELLED, completed_at=now, updated_at=now)
            .returning(Job)
        )
        result = await self._session.execute(stmt)
        job = result.scalar_one_or_none()
        await self._session.commit()
        return job

    async def claim_next_job(self, worker_id: str, lease_duration_seconds: int) -> Job | None:
        """Atomically claim the highest-priority due PENDING job using SKIP LOCKED."""
        now = _utc_now()
        lease_expires = now + timedelta(seconds=lease_duration_seconds)

        subq = (
            select(Job.id)
            .where(Job.status == JobStatus.PENDING, Job.scheduled_at <= now)
            .order_by(Job.priority.desc(), Job.scheduled_at.asc())
            .limit(1)
            .with_for_update(skip_locked=True)
            .scalar_subquery()
        )
        stmt = (
            update(Job)
            .where(Job.id == subq)
            .values(
                status=JobStatus.PROCESSING,
                locked_by=worker_id,
                locked_at=now,
                lease_expires_at=lease_expires,
                updated_at=now,
            )
            .returning(Job)
        )
        result = await self._session.execute(stmt)
        job = result.scalar_one_or_none()
        await self._session.commit()
        return job

    async def renew_lease(self, job_id: uuid.UUID, worker_id: str, lease_duration_seconds: int) -> bool:
        """Extend the lease expiration timestamp for an in-flight job owned by ``worker_id``."""
        now = _utc_now()
        new_expiry = now + timedelta(seconds=lease_duration_seconds)
        stmt = (
            update(Job)
            .where(
                Job.id == job_id,
                Job.status == JobStatus.PROCESSING,
                Job.locked_by == worker_id,
            )
            .values(lease_expires_at=new_expiry, updated_at=now)
        )
        result = await self._session.execute(stmt)
        await self._session.commit()
        return result.rowcount > 0

    async def release_lease(self, job_id: uuid.UUID, worker_id: str) -> bool:
        """Cleanly release a lease back to PENDING during graceful worker shutdown."""
        now = _utc_now()
        stmt = (
            update(Job)
            .where(
                Job.id == job_id,
                Job.status == JobStatus.PROCESSING,
                Job.locked_by == worker_id,
            )
            .values(
                status=JobStatus.PENDING,
                locked_by=None,
                locked_at=None,
                lease_expires_at=None,
                updated_at=now,
            )
        )
        result = await self._session.execute(stmt)
        await self._session.commit()
        return result.rowcount > 0

    async def reap_expired_leases(self, limit: int = 100) -> int:
        """Reset PROCESSING jobs whose lease has expired back to PENDING."""
        now = _utc_now()
        subq = (
            select(Job.id)
            .where(Job.status == JobStatus.PROCESSING, Job.lease_expires_at < now)
            .limit(limit)
            .with_for_update(skip_locked=True)
            .scalar_subquery()
        )
        stmt = (
            update(Job)
            .where(Job.id.in_(subq))
            .values(
                status=JobStatus.PENDING,
                locked_by=None,
                locked_at=None,
                lease_expires_at=None,
                last_error="Lease expired; worker likely crashed before completion.",
                updated_at=now,
            )
        )
        result = await self._session.execute(stmt)
        await self._session.commit()
        return int(result.rowcount or 0)

    async def defer_for_circuit_open(
        self,
        job_id: uuid.UUID,
        worker_id: str,
        defer_seconds: int,
        reason: str,
    ) -> None:
        """Return a job to PENDING without consuming an attempt when a host circuit is OPEN."""
        now = _utc_now()
        stmt = (
            update(Job)
            .where(
                Job.id == job_id,
                Job.status == JobStatus.PROCESSING,
                Job.locked_by == worker_id,
            )
            .values(
                status=JobStatus.PENDING,
                scheduled_at=now + timedelta(seconds=defer_seconds),
                locked_by=None,
                locked_at=None,
                lease_expires_at=None,
                last_error=reason,
                updated_at=now,
            )
        )
        await self._session.execute(stmt)
        await self._session.commit()

    async def record_delivery_outcome(
        self,
        *,
        job_id: uuid.UUID,
        worker_id: str,
        attempt_number: int,
        new_status: JobStatus,
        http_status: int | None,
        duration_ms: int,
        response_snippet: str | None,
        error_message: str | None,
        next_scheduled_at: datetime | None = None,
    ) -> None:
        """Persist JobAttempt audit entry and transition the Job status atomically."""
        now = _utc_now()
        attempt = JobAttempt(
            job_id=job_id,
            attempt_number=attempt_number,
            worker_id=worker_id,
            http_status=http_status,
            duration_ms=duration_ms,
            response_snippet=response_snippet[:1024] if response_snippet else None,
            error_message=error_message,
            created_at=now,
        )
        self._session.add(attempt)

        values: dict[str, Any] = {
            "status": new_status,
            "attempt_count": attempt_number,
            "last_http_status": http_status,
            "last_error": error_message,
            "locked_by": None,
            "locked_at": None,
            "lease_expires_at": None,
            "updated_at": now,
        }
        if new_status in (JobStatus.SUCCEEDED, JobStatus.DEAD):
            values["completed_at"] = now
        if next_scheduled_at is not None:
            values["scheduled_at"] = next_scheduled_at

        await self._session.execute(update(Job).where(Job.id == job_id).values(**values))
        await self._session.commit()

    async def replay_dlq_job(self, tenant_id: uuid.UUID, job_id: uuid.UUID) -> Job | None:
        """Reset a DEAD job back to PENDING so workers re-process it."""
        now = _utc_now()
        stmt = (
            update(Job)
            .where(
                Job.id == job_id,
                Job.tenant_id == tenant_id,
                Job.status == JobStatus.DEAD,
            )
            .values(
                status=JobStatus.PENDING,
                attempt_count=0,
                scheduled_at=now,
                locked_by=None,
                locked_at=None,
                lease_expires_at=None,
                last_error=None,
                completed_at=None,
                updated_at=now,
            )
            .returning(Job)
        )
        result = await self._session.execute(stmt)
        job = result.scalar_one_or_none()
        await self._session.commit()
        return job

    async def replay_dlq_batch(
        self, tenant_id: uuid.UUID, job_ids: list[uuid.UUID]
    ) -> tuple[list[uuid.UUID], list[uuid.UUID]]:
        """Replay multiple DEAD jobs atomically; returns ``(replayed_ids, skipped_ids)``."""
        now = _utc_now()
        stmt = (
            update(Job)
            .where(
                Job.id.in_(job_ids),
                Job.tenant_id == tenant_id,
                Job.status == JobStatus.DEAD,
            )
            .values(
                status=JobStatus.PENDING,
                attempt_count=0,
                scheduled_at=now,
                locked_by=None,
                locked_at=None,
                lease_expires_at=None,
                last_error=None,
                completed_at=None,
                updated_at=now,
            )
            .returning(Job.id)
        )
        result = await self._session.execute(stmt)
        replayed = list(result.scalars().all())
        await self._session.commit()
        replayed_set = set(replayed)
        skipped = [jid for jid in job_ids if jid not in replayed_set]
        return replayed, skipped

    async def count_by_status(self, tenant_id: uuid.UUID) -> dict[str, int]:
        """Return per-status counts for the authenticated tenant."""
        stmt = (
            select(Job.status, func.count(Job.id))
            .where(Job.tenant_id == tenant_id)
            .group_by(Job.status)
        )
        rows = (await self._session.execute(stmt)).all()
        counts = {s.value: 0 for s in JobStatus}
        for status, count in rows:
            counts[status.value] = int(count)
        return counts

    async def count_global_dlq(self) -> int:
        """Return global DEAD job count for the Prometheus DLQ gauge."""
        stmt = select(func.count(Job.id)).where(Job.status == JobStatus.DEAD)
        return int((await self._session.execute(stmt)).scalar_one())

    async def record_circuit_event(
        self, host: str, from_state: str, to_state: str, reason: str | None = None
    ) -> None:
        """Append an audit log record whenever a circuit breaker transitions state."""
        event = CircuitEvent(
            host=host,
            from_state=from_state,
            to_state=to_state,
            reason=reason,
            created_at=_utc_now(),
        )
        self._session.add(event)
        await self._session.commit()
