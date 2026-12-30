"""Integration tests for auth flow and strict multi-tenant isolation."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_auth_and_tenant_isolation(api_client: AsyncClient) -> None:
    reg_a = await api_client.post(
        "/api/v1/auth/register",
        json={"email": "tenant-a@example.com", "password": "strongpassword123"},
    )
    assert reg_a.status_code == 201
    token_a = reg_a.json()["access_token"]
    assert reg_a.json()["webhook_secret"].startswith("whsec_")

    reg_b = await api_client.post(
        "/api/v1/auth/register",
        json={"email": "tenant-b@example.com", "password": "strongpassword123"},
    )
    assert reg_b.status_code == 201
    token_b = reg_b.json()["access_token"]

    # Duplicate registration fails with 409
    dup = await api_client.post(
        "/api/v1/auth/register",
        json={"email": "tenant-a@example.com", "password": "strongpassword123"},
    )
    assert dup.status_code == 409

    # Tenant A submits a job
    created = await api_client.post(
        "/api/v1/jobs",
        headers={"Authorization": f"Bearer {token_a}", "Idempotency-Key": "iso-1"},
        json={"target_url": "http://localhost:8001/webhook/ok", "payload": {"secret": "a"}},
    )
    assert created.status_code == 201
    job_id = created.json()["id"]

    # Tenant B cannot read, cancel, or replay Tenant A's job
    headers_b = {"Authorization": f"Bearer {token_b}"}
    assert (await api_client.get(f"/api/v1/jobs/{job_id}", headers=headers_b)).status_code == 404
    assert (await api_client.post(f"/api/v1/jobs/{job_id}/cancel", headers=headers_b)).status_code == 404
    assert (await api_client.post(f"/api/v1/dlq/{job_id}/replay", headers=headers_b)).status_code == 404

    # Tenant A can rotate API key and authenticate with X-API-Key
    rot = await api_client.post(
        "/api/v1/auth/api-key/rotate",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert rot.status_code == 200
    api_key = rot.json()["api_key"]
    me_res = await api_client.get("/api/v1/auth/me", headers={"X-API-Key": api_key})
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "tenant-a@example.com"
