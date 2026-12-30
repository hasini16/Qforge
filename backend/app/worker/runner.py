"""Async worker runner with SKIP LOCKED claiming, heartbeats, and Redis wake-up."""

import asyncio
import logging
import uuid

import httpx
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.core.circuit_breaker import RedisCircuitBreaker
from app.core.metrics import WORKER_ACTIVE_JOBS
from app.logging_config import worker_id_var
from app.repositories.job_repo import JobRepository
from app.services.delivery_service import DeliveryService

logger = logging.getLogger(__name__)


class WorkerRunner:
    """Claims due jobs from PostgreSQL, sends lease heartbeats, and delivers webhooks."""

    def __init__(
        self,
        *,
        worker_id: str,
        settings: Settings,
        session_factory: async_sessionmaker[AsyncSession],
        redis: Redis,
        http_client: httpx.AsyncClient,
        stop_event: asyncio.Event,
    ) -> None:
        self.worker_id = worker_id
        self._settings = settings
        self._session_factory = session_factory
        self._redis = redis
        self._http_client = http_client
        self._stop_event = stop_event
        self._semaphore = asyncio.Semaphore(settings.WORKER_CONCURRENCY)
        self._inflight: set[asyncio.Task[None]] = set()
        self._cb = RedisCircuitBreaker(
            redis=redis,
            failure_threshold=settings.CB_FAILURE_THRESHOLD,
            recovery_timeout_sec=settings.CB_RECOVERY_TIMEOUT_SEC,
        )

    async def _heartbeat_loop(self, job_id: uuid.UUID, done_event: asyncio.Event) -> None:
        """Renew job lease every ``lease_duration / 2`` while delivery is in flight."""
        interval = max(1.0, self._settings.LEASE_DURATION_SECONDS / 2.0)
        while not done_event.is_set():
            try:
                await asyncio.wait_for(done_event.wait(), timeout=interval)
                return
            except TimeoutError:
                try:
                    async with self._session_factory() as session:
                        repo = JobRepository(session)
                        await repo.renew_lease(
                            job_id, self.worker_id, self._settings.LEASE_DURATION_SECONDS
                        )
                except Exception:
                    logger.exception("Failed to renew lease heartbeat")

    async def _process_job(self, job_id: uuid.UUID) -> None:
        """Execute a single claimed job with lease heartbeat and clean cancellation handling."""
        WORKER_ACTIVE_JOBS.labels(worker_id=self.worker_id).inc()
        done_event = asyncio.Event()
        heartbeat_task = asyncio.create_task(self._heartbeat_loop(job_id, done_event))

        try:
            async with self._session_factory() as session:
                repo = JobRepository(session)
                record = await repo.get_with_tenant(job_id)
                if record is None:
                    return
                job, tenant = record
                delivery = DeliveryService(
                    session=session,
                    http_client=self._http_client,
                    circuit_breaker=self._cb,
                )
                await delivery.deliver(job, tenant, self.worker_id)
        except asyncio.CancelledError:
            async with self._session_factory() as session:
                repo = JobRepository(session)
                await repo.release_lease(job_id, self.worker_id)
            raise
        except Exception:
            logger.exception("Unhandled exception while processing job")
        finally:
            done_event.set()
            heartbeat_task.cancel()
            try:
                await heartbeat_task
            except asyncio.CancelledError:
                pass
            WORKER_ACTIVE_JOBS.labels(worker_id=self.worker_id).dec()
            self._semaphore.release()

    async def _listen_wakeup(self, wake_event: asyncio.Event) -> None:
        """Subscribe to Redis Pub/Sub channel to wake the claim loop immediately."""
        pubsub = self._redis.pubsub()
        try:
            await pubsub.subscribe(self._settings.REDIS_WAKEUP_CHANNEL)
            while not self._stop_event.is_set():
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if msg is not None:
                    wake_event.set()
        except Exception:
            logger.warning("Redis wake-up listener disconnected; relying on polling fallback.")
        finally:
            await pubsub.aclose()

    async def run(self) -> None:
        """Run the claim loop until shutdown, then drain in-flight deliveries gracefully."""
        worker_id_var.set(self.worker_id)
        wake_event = asyncio.Event()
        listener_task = asyncio.create_task(self._listen_wakeup(wake_event))
        logger.info(
            "Worker runner started",
            extra={"extra_fields": {"concurrency": self._settings.WORKER_CONCURRENCY}},
        )

        try:
            while not self._stop_event.is_set():
                await self._semaphore.acquire()
                if self._stop_event.is_set():
                    self._semaphore.release()
                    break

                try:
                    async with self._session_factory() as session:
                        repo = JobRepository(session)
                        job = await repo.claim_next_job(
                            worker_id=self.worker_id,
                            lease_duration_seconds=self._settings.LEASE_DURATION_SECONDS,
                        )
                except Exception:
                    self._semaphore.release()
                    logger.exception("Database error while claiming job")
                    await asyncio.sleep(self._settings.POLL_INTERVAL_SECONDS)
                    continue

                if job is None:
                    self._semaphore.release()
                    wake_event.clear()
                    try:
                        await asyncio.wait_for(
                            wake_event.wait(), timeout=self._settings.POLL_INTERVAL_SECONDS
                        )
                    except TimeoutError:
                        continue
                    continue

                task = asyncio.create_task(self._process_job(job.id))
                self._inflight.add(task)
                task.add_done_callback(self._inflight.discard)
        finally:
            listener_task.cancel()
            try:
                await listener_task
            except asyncio.CancelledError:
                pass

            if self._inflight:
                logger.info(
                    "Draining in-flight webhook deliveries",
                    extra={"extra_fields": {"count": len(self._inflight)}},
                )
                done, pending = await asyncio.wait(
                    self._inflight, timeout=self._settings.SHUTDOWN_TIMEOUT_SECONDS
                )
                for task in pending:
                    task.cancel()
                if pending:
                    await asyncio.gather(*pending, return_exceptions=True)

            logger.info("Worker runner stopped gracefully")
