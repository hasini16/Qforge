# QueueForge

**Distributed Job Scheduler & Reliable Webhook Delivery Engine** built with **FastAPI + asyncio**, **PostgreSQL** (`FOR UPDATE SKIP LOCKED`), **Redis** (atomic Lua token bucket, Pub/Sub wake-up, shared per-host circuit breaker), **React + TypeScript + Tailwind CSS**, **Prometheus/Grafana**, and **GitHub Actions CI**.

## Key Capabilities

- **Multi-Tenant Auth & Isolation:** Argon2id password hashing, JWT access tokens, rotatable `X-API-Key` credentials, and strict `tenant_id` scoping on every query.
- **Durable Idempotent Scheduling:** Immediate, delayed (`run_at` / `delay_seconds`), and prioritized (`1–10`) jobs with atomic `INSERT ... ON CONFLICT DO NOTHING` deduplication on `(tenant_id, idempotency_key)`.
- **Atomic Rate Limiting:** Per-tenant Redis token bucket executed inside a single Lua script with `Retry-After`, `X-RateLimit-Limit`, and `X-RateLimit-Remaining` headers.
- **Crash-Resilient Worker Pool:** PostgreSQL `FOR UPDATE SKIP LOCKED` claiming, lease heartbeats, expired-lease reaper recovery, Redis Pub/Sub wake-up with polling fallback, and graceful `SIGTERM` draining.
- **Reliable Webhook Delivery:** HMAC-SHA256 signing (`X-QueueForge-Signature`, `X-QueueForge-Timestamp`, `X-QueueForge-Delivery-Id`), SSRF private-IP guard, full-jitter exponential backoff, DLQ with single/batch replay, and shared per-host circuit breakers.
- **Observability:** Structured JSON logs with `contextvars`, `/metrics` Prometheus exposition, `/health/live` & `/health/ready` probes, and a pre-provisioned Grafana dashboard.

## Architecture

```mermaid
flowchart LR
    Client["Client / Ops Console (React)"] -->|JWT / API Key| API["FastAPI API"]
    API -->|Token Bucket Lua / Wake-up| Redis[("Redis 7")]
    API -->|Idempotent Enqueue| PG[("PostgreSQL 16")]
    PG -->|"FOR UPDATE SKIP LOCKED"| W1["Worker Replica 1"]
    PG -->|"FOR UPDATE SKIP LOCKED"| W2["Worker Replica 2"]
    Redis -.->|"Pub/Sub + Circuit Breaker"| W1
    Redis -.->|"Pub/Sub + Circuit Breaker"| W2
    W1 -->|"HMAC-SHA256 Webhook"| Target["Target / Simulator (:8001)"]
    W2 -->|"HMAC-SHA256 Webhook"| Target
    Prom["Prometheus (:9090)"] -->|/metrics| API
    Grafana["Grafana (:3000)"] --> Prom
```

## 3-Command Quickstart

```bash
cp .env.example .env
docker compose up --build -d
open http://localhost:8000/docs   # Grafana: http://localhost:3000 (admin/admin)
```

To run the Ops Console locally:

```bash
cd frontend && cp .env.example .env && npm install && npm run dev
```

## Common Commands (`Makefile`)

| Command | Description |
| :--- | :--- |
| `make up` | Build and start Postgres, Redis, API, 2 workers, simulator, Prometheus, Grafana |
| `make down` | Stop stack and remove volumes |
| `make test` | Run pytest unit, integration, concurrency, and chaos tests |
| `make lint` | Run `ruff check` on backend |
| `make typecheck` | Run `mypy` on backend |
| `make frontend-build` | Build the React ops console |
| `make bench` | Run headless Locust load test |

## Documentation

- [Architecture & Failure Modes](docs/ARCHITECTURE.md)
- [API Reference](docs/API.md)
- [Deployment Guide (Render + Vercel + Docker)](docs/DEPLOYMENT.md)
- [Benchmark Template & Reproduction](docs/BENCHMARKS.md)
