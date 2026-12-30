# QueueForge API Reference

Base URL (local): `http://localhost:8000`

## Authentication

All `/api/v1/*` endpoints (except `/auth/register` and `/auth/login`) accept either:
- `Authorization: Bearer <jwt_token>`
- `X-API-Key: qf_live_...`

## Endpoints

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/health/live` | Liveness probe |
| `GET` | `/health/ready` | Readiness probe (verifies PostgreSQL + Redis) |
| `GET` | `/metrics` | Prometheus metrics exposition |
| `POST` | `/api/v1/auth/register` | Register tenant, returns JWT & `webhook_secret` |
| `POST` | `/api/v1/auth/login` | Login and obtain JWT |
| `GET` | `/api/v1/auth/me` | Get authenticated tenant profile |
| `POST` | `/api/v1/auth/api-key/rotate` | Generate/rotate programmatic API key |
| `POST` | `/api/v1/jobs` | Enqueue job idempotently (`201` new / `200` duplicate) |
| `GET` | `/api/v1/jobs` | List tenant jobs (`status`, `limit`, `offset`) |
| `GET` | `/api/v1/jobs/{job_id}` | Inspect job details |
| `GET` | `/api/v1/jobs/{job_id}/attempts` | Chronological delivery attempts |
| `POST` | `/api/v1/jobs/{job_id}/cancel` | Cancel a `PENDING` job |
| `GET` | `/api/v1/dlq` | List `DEAD` jobs |
| `POST` | `/api/v1/dlq/{job_id}/replay` | Replay one `DEAD` job |
| `POST` | `/api/v1/dlq/replay-batch` | Replay up to 100 `DEAD` jobs |
| `GET` | `/api/v1/ops/stats` | Aggregated status counts |
| `GET` | `/api/v1/ops/circuits` | Per-host circuit breaker states |

## Examples

### Register a Tenant

```bash
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"ops@example.com","password":"strongpassword123"}'
```

### Submit an Idempotent Delayed Job

```bash
curl -X POST http://localhost:8000/api/v1/jobs \
  -H "Authorization: Bearer $TOKEN" \
  -H "Idempotency-Key: order-created-9981" \
  -H "Content-Type: application/json" \
  -d '{
    "target_url": "http://simulator:8001/webhook/ok",
    "payload": {"event": "order.created", "order_id": "9981"},
    "priority": 8,
    "delay_seconds": 10
  }'
```

### Replay a Dead-Letter Job

```bash
curl -X POST http://localhost:8000/api/v1/dlq/$JOB_ID/replay \
  -H "Authorization: Bearer $TOKEN"
```
