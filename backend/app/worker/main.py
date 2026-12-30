"""Standalone QueueForge worker entrypoint with SIGTERM/SIGINT graceful shutdown."""

import asyncio
import logging
import os
import signal
import socket
import uuid

import httpx
from redis.asyncio import Redis

from app.config import get_settings
from app.db.session import dispose_engine, get_session_factory
from app.logging_config import configure_logging
from app.worker.reaper import run_reaper_loop
from app.worker.runner import WorkerRunner

logger = logging.getLogger(__name__)


def _build_worker_id(configured: str | None) -> str:
    if configured:
        return configured
    return f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:6]}"


async def main() -> None:
    """Boot the worker runner and expired-lease reaper with signal handlers."""
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    worker_id = _build_worker_id(settings.WORKER_ID)

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    def _handle_signal(sig_name: str) -> None:
        logger.info("Shutdown signal received", extra={"extra_fields": {"signal": sig_name}})
        stop_event.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, _handle_signal, sig.name)
        except NotImplementedError:
            pass

    redis = Redis.from_url(settings.REDIS_URL, decode_responses=True)
    session_factory = get_session_factory()
    timeout = httpx.Timeout(
        connect=settings.WEBHOOK_CONNECT_TIMEOUT_SECONDS,
        read=settings.WEBHOOK_READ_TIMEOUT_SECONDS,
        write=settings.WEBHOOK_READ_TIMEOUT_SECONDS,
        pool=settings.WEBHOOK_CONNECT_TIMEOUT_SECONDS,
    )

    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as http_client:
        runner = WorkerRunner(
            worker_id=worker_id,
            settings=settings,
            session_factory=session_factory,
            redis=redis,
            http_client=http_client,
            stop_event=stop_event,
        )
        reaper_task = asyncio.create_task(
            run_reaper_loop(
                session_factory=session_factory,
                stop_event=stop_event,
                interval_seconds=settings.REAPER_INTERVAL_SECONDS,
            )
        )
        try:
            await runner.run()
        finally:
            stop_event.set()
            await reaper_task
            await redis.aclose()
            await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
