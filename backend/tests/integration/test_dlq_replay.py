"""Integration test for DLQ transitions (non-retryable 400 / exhausted 500) and replay."""

import httpx
import pytest
import respx
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import JobStatus
from app.repositories.job_repo import JobRepository
from app.services.delivery_service import DeliveryService


@pytest.mark.asyncio
async def test_non_retryable_400_goes_to_dlq_and_replays(
    api_client: AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    reg = await api_client.post(
        "/api/v1/auth/register",
        json={"email": "dlq@example.com", "password": "strongpassword123"},
    )
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "dlq-400"}

    created = await api_client.post(
        "/api/v1/jobs",
        headers=headers,
        json={"target_url": "https://webhook.example.test/fail400", "payload": {"x": 1}},
    )
    assert created.status_code == 201
    job_id = created.json()["id"]

    with respx.mock:
        respx.post("https://webhook.example.test/fail400").mock(
            return_value=httpx.Response(400, text="Bad payload")
        )
        async with db_session_factory() as session:
            repo = JobRepository(session)
            claimed = await repo.claim_next_job("worker-test", lease_duration_seconds=30)
            assert claimed is not None
            job, tenant = await repo.get_with_tenant(claimed.id)  # type: ignore[misc]
            async with httpx.AsyncClient() as http_client:
                outcome = await DeliveryService(session, http_client).deliver(
                    job, tenant, "worker-test"
                )
            assert outcome == JobStatus.DEAD

    dlq_res = await api_client.get("/api/v1/dlq", headers={"Authorization": f"Bearer {token}"})
    assert dlq_res.status_code == 200
    assert dlq_res.json()["total"] == 1
    assert dlq_res.json()["items"][0]["id"] == job_id

    replay_res = await api_client.post(
        f"/api/v1/dlq/{job_id}/replay",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert replay_res.status_code == 200
    assert replay_res.json()["status"] == "PENDING"
    assert replay_res.json()["attempt_count"] == 0
