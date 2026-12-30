"""Outbound HTTP webhook delivery service with HMAC signing, retries, and circuit breaking."""

import json
import logging
import time
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.backoff import calculate_backoff_seconds
from app.core.circuit_breaker import CircuitState, RedisCircuitBreaker
from app.core.metrics import (
    DLQ_TOTAL,
    JOBS_COMPLETED_TOTAL,
    JOB_DISPATCH_LATENCY_SECONDS,
    WEBHOOK_DELIVERY_DURATION_SECONDS,
)
from app.core.security import sign_webhook_payload
from app.core.ssrf import UnsafeWebhookURLError, extract_host, validate_webhook_url
from app.db.models import Job, JobStatus, Tenant
from app.logging_config import attempt_number_var, job_id_var, tenant_id_var, worker_id_var
from app.repositories.job_repo import JobRepository

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = frozenset({408, 429})


def is_retryable_status(status_code: int | None) -> bool:
    """Return True if an HTTP response status warrants retry."""
    if status_code is None:
        return True
    return status_code in RETRYABLE_STATUS_CODES or status_code >= 500


class DeliveryService:
    """Executes outbound webhook calls with leases, HMAC signing, and circuit breakers."""

    def __init__(
        self,
        session: AsyncSession,
        http_client: httpx.AsyncClient,
        circuit_breaker: RedisCircuitBreaker | None = None,
    ) -> None:
        self._repo = JobRepository(session)
        self._http_client = http_client
        self._cb = circuit_breaker
        self._settings = get_settings()

    async def deliver(self, job: Job, tenant: Tenant, worker_id: str) -> JobStatus:
        """Attempt delivery of a claimed job and persist its outcome or retry schedule."""
        now = datetime.now(timezone.utc)
        attempt_number = job.attempt_count + 1
        host = extract_host(job.target_url)

        tenant_id_var.set(str(tenant.id))
        job_id_var.set(str(job.id))
        worker_id_var.set(worker_id)
        attempt_number_var.set(attempt_number)

        dispatch_latency = max(0.0, (now - job.scheduled_at).total_seconds())
        JOB_DISPATCH_LATENCY_SECONDS.observe(dispatch_latency)

        # Defense-in-depth SSRF re-validation at delivery time
        try:
            validate_webhook_url(
                job.target_url,
                allow_private=self._settings.ALLOW_PRIVATE_WEBHOOK_TARGETS,
            )
        except UnsafeWebhookURLError as exc:
            await self._repo.record_delivery_outcome(
                job_id=job.id,
                worker_id=worker_id,
                attempt_number=attempt_number,
                new_status=JobStatus.DEAD,
                http_status=None,
                duration_ms=0,
                response_snippet=None,
                error_message=f"SSRF blocked: {exc}",
            )
            JOBS_COMPLETED_TOTAL.labels(status=JobStatus.DEAD.value).inc()
            DLQ_TOTAL.set(await self._repo.count_global_dlq())
            return JobStatus.DEAD

        # Shared per-host circuit breaker gate
        if self._cb is not None:
            allowed = await self._cb.allow_request(host)
            if not allowed:
                await self._repo.defer_for_circuit_open(
                    job_id=job.id,
                    worker_id=worker_id,
                    defer_seconds=self._settings.CB_DEFER_SECONDS,
                    reason=f"Circuit breaker OPEN for host '{host}'; deferred.",
                )
                logger.info("Deferred job due to open circuit breaker", extra={"extra_fields": {"host": host}})
                return JobStatus.PENDING

        body_bytes = json.dumps(job.payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        signature, timestamp = sign_webhook_payload(tenant.webhook_secret, body_bytes)

        outbound_headers = {
            **{str(k): str(v) for k, v in (job.headers or {}).items()},
            "Content-Type": "application/json",
            "User-Agent": "QueueForge-Webhook/1.0",
            "X-QueueForge-Signature": signature,
            "X-QueueForge-Timestamp": timestamp,
            "X-QueueForge-Delivery-Id": f"{job.id}:{attempt_number}",
        }

        start = time.perf_counter()
        http_status: int | None = None
        response_snippet: str | None = None
        error_message: str | None = None
        succeeded = False

        try:
            response = await self._http_client.request(
                method=job.http_method,
                url=job.target_url,
                content=body_bytes,
                headers=outbound_headers,
            )
            http_status = response.status_code
            response_snippet = response.text[:1024] if response.text else None
            if 200 <= http_status < 300:
                succeeded = True
            else:
                error_message = f"Target responded with HTTP {http_status}"
        except httpx.TimeoutException as exc:
            error_message = f"Webhook request timed out: {exc}"
        except httpx.HTTPError as exc:
            error_message = f"Webhook network error: {exc}"

        duration_seconds = time.perf_counter() - start
        duration_ms = int(duration_seconds * 1000)
        WEBHOOK_DELIVERY_DURATION_SECONDS.observe(duration_seconds)

        if succeeded:
            if self._cb is not None:
                await self._cb.record_success(host)
            await self._repo.record_delivery_outcome(
                job_id=job.id,
                worker_id=worker_id,
                attempt_number=attempt_number,
                new_status=JobStatus.SUCCEEDED,
                http_status=http_status,
                duration_ms=duration_ms,
                response_snippet=response_snippet,
                error_message=None,
            )
            JOBS_COMPLETED_TOTAL.labels(status=JobStatus.SUCCEEDED.value).inc()
            logger.info("Webhook delivered successfully", extra={"extra_fields": {"http_status": http_status, "duration_ms": duration_ms}})
            return JobStatus.SUCCEEDED

        retryable = is_retryable_status(http_status)
        if retryable and self._cb is not None:
            prev_state, new_state = await self._cb.record_failure(host)
            if prev_state != new_state:
                await self._repo.record_circuit_event(
                    host=host,
                    from_state=prev_state.value,
                    to_state=new_state.value,
                    reason=error_message,
                )

        if retryable and attempt_number < job.max_attempts:
            delay = calculate_backoff_seconds(
                attempt=attempt_number,
                base_seconds=self._settings.BACKOFF_BASE_SECONDS,
                max_seconds=self._settings.BACKOFF_MAX_SECONDS,
            )
            next_run = datetime.now(timezone.utc) + timedelta(seconds=delay)
            await self._repo.record_delivery_outcome(
                job_id=job.id,
                worker_id=worker_id,
                attempt_number=attempt_number,
                new_status=JobStatus.PENDING,
                http_status=http_status,
                duration_ms=duration_ms,
                response_snippet=response_snippet,
                error_message=error_message,
                next_scheduled_at=next_run,
            )
            logger.warning(
                "Webhook delivery failed; scheduled retry",
                extra={"extra_fields": {"http_status": http_status, "retry_in_sec": round(delay, 2)}},
            )
            return JobStatus.PENDING

        # Non-retryable 4xx or exhausted retries -> Dead-Letter Queue
        await self._repo.record_delivery_outcome(
            job_id=job.id,
            worker_id=worker_id,
            attempt_number=attempt_number,
            new_status=JobStatus.DEAD,
            http_status=http_status,
            duration_ms=duration_ms,
            response_snippet=response_snippet,
            error_message=error_message,
        )
        JOBS_COMPLETED_TOTAL.labels(status=JobStatus.DEAD.value).inc()
        DLQ_TOTAL.set(await self._repo.count_global_dlq())
        logger.error(
            "Webhook job moved to DLQ",
            extra={"extra_fields": {"http_status": http_status, "retryable": retryable}},
        )
        return JobStatus.DEAD
