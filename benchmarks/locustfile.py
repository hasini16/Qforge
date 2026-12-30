"""Locust load scenario mixing webhook job enqueues and status reads."""

import uuid

from locust import HttpUser, between, task


class QueueForgeUser(HttpUser):
    """Simulates a tenant submitting idempotent jobs and polling queue metrics."""

    wait_time = between(0.1, 0.5)

    def on_start(self) -> None:
        email = f"bench-{uuid.uuid4().hex[:8]}@example.com"
        resp = self.client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "benchmark-password-123"},
        )
        resp.raise_for_status()
        token = resp.json()["access_token"]
        self.headers = {"Authorization": f"Bearer {token}"}

    @task(4)
    def enqueue_job(self) -> None:
        key = f"bench-{uuid.uuid4().hex}"
        self.client.post(
            "/api/v1/jobs",
            headers={**self.headers, "Idempotency-Key": key},
            json={
                "target_url": "http://simulator:8001/webhook/ok",
                "payload": {"event": "bench.ping", "id": key},
                "priority": 5,
            },
            name="POST /api/v1/jobs",
        )

    @task(1)
    def get_stats(self) -> None:
        self.client.get("/api/v1/ops/stats", headers=self.headers, name="GET /api/v1/ops/stats")

    @task(1)
    def list_jobs(self) -> None:
        self.client.get("/api/v1/jobs?limit=20", headers=self.headers, name="GET /api/v1/jobs")
