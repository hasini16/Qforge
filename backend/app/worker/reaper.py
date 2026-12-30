"""Expired-lease reaper loop recovering jobs from crashed workers."""

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.repositories.job_repo import JobRepository

logger = logging.getLogger(__name__)


async def run_reaper_once(session_factory: async_sessionmaker[AsyncSession]) -> int:
    """Execute a single pass resetting expired PROCESSING leases to PENDING."""
    async with session_factory() as session:
        repo = JobRepository(session)
        recovered = await repo.reap_expired_leases()
        if recovered > 0:
            logger.warning(
                "Reaped expired job leases back to PENDING",
                extra={"extra_fields": {"recovered_count": recovered}},
            )
        return recovered


async def run_reaper_loop(
    session_factory: async_sessionmaker[AsyncSession],
    stop_event: asyncio.Event,
    interval_seconds: float = 5.0,
) -> None:
    """Periodically reap expired leases until ``stop_event`` is set."""
    logger.info("Lease reaper started", extra={"extra_fields": {"interval_seconds": interval_seconds}})
    while not stop_event.is_set():
        try:
            await run_reaper_once(session_factory)
        except Exception:
            logger.exception("Error during expired-lease reap cycle")

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
        except TimeoutError:
            continue
    logger.info("Lease reaper stopped")
