"""Integration test verifying concurrent idempotency-key deduplication."""

import asyncio

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_concurrent_idempotency_deduplication(api_client: AsyncClient) -> None:
    reg = await api_client.post(
        "/api/v1/auth/register",
        json={"email": "idem@example.com", "password": "strongpassword123"},
    )
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "dedupe-key-42"}
    body = {"target_url": "http://localhost:8001/webhook/ok", "payload": {"n": 1}}

    responses = await asyncio.gather(
        *[api_client.post("/api/v1/jobs", headers=headers, json=body) for _ in range(10)]
    )

    statuses = [r.status_code for r in responses]
    ids = {r.json()["id"] for r in responses}

    assert statuses.count(201) == 1
    assert statuses.count(200) == 9
    assert len(ids) == 1
