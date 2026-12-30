# Recorded Benchmarks

> Values below are intentionally blank placeholders. Run the reproducible script locally against your hardware and paste your real outputs.

## Environment

- **CPU / RAM:** `[Run locally to populate]`
- **Docker Compose Config:** 1 API replica, 2 worker replicas (`WORKER_CONCURRENCY=10`), PostgreSQL 16, Redis 7
- **Command:**

```bash
docker compose up --build -d
HOST=http://localhost:8000 USERS=50 SPAWN_RATE=10 DURATION=60s ./benchmarks/run_benchmark.sh
```

## Load Test Results

| Endpoint | Requests | Failures | RPS | P50 (ms) | P95 (ms) | P99 (ms) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `POST /api/v1/jobs` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| `GET /api/v1/ops/stats` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| `GET /api/v1/jobs` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |

## Chaos Lease-Recovery Evidence

- **Command:** `cd backend && pytest tests/chaos/test_lease_recovery.py -v`
- **Outcome:** `[Run locally to populate]`
