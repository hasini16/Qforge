"""Chaos test verifying expired lease recovery after a simulated worker crash."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.security import generate_webhook_secret, hash_password
from app.db.models import Job, JobStatus
from app.repositories.job_repo import JobRepository
from app.repositories.tenant_repo import TenantRepository
from app.worker.reaper import run_reaper_once


@pytest.mark.asyncio
async def test_expired_lease_is_reaped_and_reclaimed(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with db_session_factory() as session:
        tenant = await TenantRepository(session).create(
            email="chaos@example.com",
            password_hash=hash_password("password123"),
            webhook_secret=generate_webhook_secret(),
        )
        repo = JobRepository(session)
        job, _ = await repo.create_idempotent(
            tenant_id=tenant.id,
            idempotency_key="crash-job-1",
            target_url="http://localhost:8001/webhook/ok",
            http_method="POST",
            payload={"critical": True},
            headers={},
            priority=10,
            max_attempts=5,
            scheduled_at=datetime.now(timezone.utc),
        )
        claimed = await repo.claim_next_job("dead-worker-1", lease_duration_seconds=30)
        assert claimed is not None
        assert claimed.locked_by == "dead-worker-1"

        # Simulate worker crash by backdating lease_expires_at into the past
        await session.execute(
            update(Job)
            .where(Job.id == job.id)
            .values(lease_expires_at=datetime.now(timezone.utc) - timedelta(seconds=60))
        )
        await session.commit()

    recovered = await run_reaper_once(db_session_factory)
    assert recovered == 1

    async with db_session_factory() as session:
        reclaimed = await JobRepository(session).claim_next_job("healthy-worker-2", lease_duration_seconds=30)
        assert reclaimed is not None
        assert reclaimed.id == job.id
        assert reclaimed.status == JobStatus.PROCESSING
        assert reclaimed.locked_by == "healthy-worker-2"
