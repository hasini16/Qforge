"""Concurrency test proving SKIP LOCKED claims every job exactly once."""

import asyncio
from datetime import datetime, timezone

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.security import generate_webhook_secret, hash_password
from app.repositories.job_repo import JobRepository
from app.repositories.tenant_repo import TenantRepository


@pytest.mark.asyncio
async def test_concurrent_workers_claim_each_job_once(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    total_jobs = 30
    async with db_session_factory() as session:
        tenant = await TenantRepository(session).create(
            email="workers@example.com",
            password_hash=hash_password("password123"),
            webhook_secret=generate_webhook_secret(),
        )
        repo = JobRepository(session)
        now = datetime.now(timezone.utc)
        for i in range(total_jobs):
            await repo.create_idempotent(
                tenant_id=tenant.id,
                idempotency_key=f"conc-{i}",
                target_url="http://localhost:8001/webhook/ok",
                http_method="POST",
                payload={"idx": i},
                headers={},
                priority=5,
                max_attempts=3,
                scheduled_at=now,
            )

    async def worker_loop(worker_id: str) -> list[str]:
        claimed_ids: list[str] = []
        while True:
            async with db_session_factory() as session:
                job = await JobRepository(session).claim_next_job(worker_id, lease_duration_seconds=30)
            if job is None:
                break
            claimed_ids.append(str(job.id))
        return claimed_ids

    results = await asyncio.gather(*[worker_loop(f"w-{i}") for i in range(5)])
    all_claimed = [jid for batch in results for jid in batch]

    assert len(all_claimed) == total_jobs
    assert len(set(all_claimed)) == total_jobs
