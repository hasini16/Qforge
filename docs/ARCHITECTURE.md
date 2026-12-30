# QueueForge Architecture

## Component Overview

```mermaid
flowchart TB
    subgraph ControlPlane["Control Plane"]
        API["FastAPI Service"]
        Auth["Auth / API Keys"]
        RL["Redis Lua Token Bucket"]
    end

    subgraph Storage["Durable & Shared State"]
        PG[("PostgreSQL 16 (Source of Truth)")]
        Redis[("Redis 7 (Signals & Breakers)")]
    end

    subgraph DataPlane["Worker Pool"]
        Runner["WorkerRunner (SKIP LOCKED)"]
        Reaper["Lease Reaper"]
        Delivery["DeliveryService (HMAC + Retries)"]
    end

    API --> Auth
    API --> RL --> Redis
    API --> PG
    API -.->|PUBLISH wakeup| Redis
    Runner --> PG
    Runner --> Delivery
    Delivery --> Redis
    Reaper --> PG
```

## Job Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> PENDING: Enqueue (idempotent)
    PENDING --> CANCELLED: Cancel API
    PENDING --> PROCESSING: Worker claim (SKIP LOCKED)
    PROCESSING --> SUCCEEDED: HTTP 2xx
    PROCESSING --> PENDING: Retryable error (backoff) / Lease expired / Circuit OPEN
    PROCESSING --> DEAD: Non-retryable 4xx or max_attempts exhausted
    DEAD --> PENDING: DLQ Replay API
```

## Design Trade-Offs

### PostgreSQL `FOR UPDATE SKIP LOCKED` vs. Redis Streams

| Dimension | PostgreSQL `SKIP LOCKED` (Chosen) | Redis Streams |
| :--- | :--- | :--- |
| Durability | Full ACID persistence, survives crashes without AOF lag | Depends on AOF fsync settings |
| Idempotency & Querying | Single transaction with `UNIQUE (tenant_id, idempotency_key)` & rich SQL filtering | Requires secondary DB anyway for audit history |
| Delayed / Priority Scheduling | Native composite partial index `(priority DESC, scheduled_at ASC) WHERE status = 'PENDING'` | Requires custom sorted-set pump loops |
| Throughput Ceiling | Ideal for hundreds to low thousands of jobs/sec per primary | Higher raw throughput for ultra-high-frequency streams |

To avoid tight polling latency, QueueForge layers a **best-effort Redis Pub/Sub wake-up signal** on top of PostgreSQL. If Redis drops a message, workers still pick up jobs within `POLL_INTERVAL_SECONDS`.

## Delivery Guarantees & Failure Modes

- **At-least-once delivery:** If a worker dies *after* the remote webhook accepts the HTTP request but *before* committing `SUCCEEDED` to PostgreSQL, the lease reaper re-queues the job. Downstream receivers should deduplicate using `X-QueueForge-Delivery-Id` or the job's `idempotency_key`.
- **Expired lease recovery:** In-flight jobs receive heartbeats every `LEASE_DURATION_SECONDS / 2`. If a worker crashes abruptly, the reaper resets any job with `lease_expires_at < now()` back to `PENDING`.
- **Per-host circuit breaker:** Stored in Redis hashes so every worker replica shares state. After `CB_FAILURE_THRESHOLD` consecutive retryable failures, the breaker opens for `CB_RECOVERY_TIMEOUT_SEC`, deferring jobs cleanly instead of burning retry budgets.
- **SSRF defense-in-depth:** Target URLs are validated on submission *and* immediately prior to outbound delivery to mitigate DNS rebinding and cloud metadata (`169.254.169.254`) exfiltration.
