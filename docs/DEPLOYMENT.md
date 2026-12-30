# Deployment Guide (Docker Compose, Render & Vercel)

## 1. Local Docker Compose

```bash
cp .env.example .env
docker compose up --build -d
curl http://localhost:8000/health/ready
```

## 2. Backend & Workers on Render

1. Push the repository to GitHub.
2. In Render, select **New -> Blueprint** and point to `render.yaml`.
3. Render automatically provisions:
   - `queueforge-db` (PostgreSQL 16)
   - `queueforge-redis` (Redis / Key Value)
   - `queueforge-api` (FastAPI web service, runs `alembic upgrade head` in `preDeployCommand`)
   - `queueforge-worker` (Background worker running `python -m app.worker.main`)
4. Supply `CORS_ALLOWED_ORIGINS` on `queueforge-api` with your Vercel URL (e.g. `https://queueforge.vercel.app`).
5. Confirm `ALLOW_PRIVATE_WEBHOOK_TARGETS=false` in production so SSRF protection is active.

## 3. Ops Console on Vercel

1. In Vercel, import the same GitHub repository.
2. Set **Root Directory** to `frontend`.
3. Add environment variable:
   - `VITE_API_BASE_URL` = `https://<your-render-api-service>.onrender.com`
4. Deploy. `frontend/vercel.json` handles SPA rewrites so `/jobs` and `/dlq` never 404 on refresh.

## 4. Post-Deploy Checklist

- `GET https://<api>/health/ready` returns `{"status":"ready","database":"ok","redis":"ok"}`.
- Register a test tenant via the Vercel Ops Console.
- Enqueue a webhook pointing to a public HTTPS endpoint (e.g. webhook.site) and verify delivery + `X-QueueForge-Signature`.
