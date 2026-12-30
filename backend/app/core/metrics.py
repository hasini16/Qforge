"""Prometheus metric definitions for QueueForge."""

from prometheus_client import Counter, Gauge, Histogram

JOBS_ENQUEUED_TOTAL = Counter(
    "queueforge_jobs_enqueued_total",
    "Total number of jobs enqueued.",
    ["tenant_id", "priority"],
)

JOBS_COMPLETED_TOTAL = Counter(
    "queueforge_jobs_completed_total",
    "Total number of jobs reaching a terminal or retry outcome.",
    ["status"],
)

JOB_DISPATCH_LATENCY_SECONDS = Histogram(
    "queueforge_job_dispatch_latency_seconds",
    "Elapsed time between scheduled_at and worker claim.",
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 15.0, 30.0, 60.0),
)

WEBHOOK_DELIVERY_DURATION_SECONDS = Histogram(
    "queueforge_webhook_delivery_duration_seconds",
    "Duration of outbound HTTP webhook delivery attempts.",
    buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 15.0),
)

WORKER_ACTIVE_JOBS = Gauge(
    "queueforge_worker_active_jobs",
    "Number of jobs currently being processed by workers.",
    ["worker_id"],
)

DLQ_TOTAL = Gauge(
    "queueforge_dlq_total",
    "Current count of jobs in the Dead-Letter Queue (DEAD status).",
)

CIRCUIT_BREAKER_STATE = Gauge(
    "queueforge_circuit_breaker_state",
    "State of per-host circuit breaker (0=closed, 1=open, 2=half_open).",
    ["host"],
)

RATE_LIMIT_REJECTED_TOTAL = Counter(
    "queueforge_rate_limit_rejected_total",
    "Total number of API requests rejected by the Redis token bucket.",
    ["tenant_id"],
)
