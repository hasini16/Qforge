"""Built-in webhook receiver simulator with failure modes and HMAC verification."""

import asyncio
import hashlib
import hmac
import os
import random
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Request, Response, status

app = FastAPI(title="QueueForge Webhook Simulator", version="1.0.0")

ModeType = Literal["ok", "slow", "flaky", "fail_500", "fail_400"]

DEFAULT_MODE: ModeType = os.getenv("SIMULATOR_MODE", "ok")  # type: ignore[assignment]
DEFAULT_DELAY_MS: int = int(os.getenv("SIMULATOR_DELAY_MS", "2000"))
FLAKY_FAIL_PROB: float = float(os.getenv("SIMULATOR_FLAKY_FAIL_PROB", "0.5"))


@app.get("/health")
async def health() -> dict[str, str]:
    """Return simulator health status."""
    return {"status": "ok"}


@app.post("/webhook")
@app.post("/webhook/{mode}")
async def receive_webhook(
    request: Request,
    response: Response,
    mode: ModeType | None = None,
    delay_ms: int | None = None,
    x_queueforge_signature: str | None = Header(default=None),
    x_queueforge_timestamp: str | None = Header(default=None),
    x_queueforge_delivery_id: str | None = Header(default=None),
) -> dict[str, object]:
    """Simulate downstream webhook responses under configurable failure modes."""
    active_mode: ModeType = mode or DEFAULT_MODE
    body = await request.body()

    if active_mode == "slow":
        wait_sec = (delay_ms if delay_ms is not None else DEFAULT_DELAY_MS) / 1000.0
        await asyncio.sleep(wait_sec)
        return {
            "received": True,
            "mode": "slow",
            "delayed_ms": int(wait_sec * 1000),
            "delivery_id": x_queueforge_delivery_id,
        }

    if active_mode == "flaky":
        if random.random() < FLAKY_FAIL_PROB:
            response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
            return {"received": False, "mode": "flaky", "error": "Simulated transient 500 error"}
        return {"received": True, "mode": "flaky", "delivery_id": x_queueforge_delivery_id}

    if active_mode == "fail_500":
        response.status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        return {"received": False, "mode": "fail_500", "error": "Simulated deterministic 500 error"}

    if active_mode == "fail_400":
        response.status_code = status.HTTP_400_BAD_REQUEST
        return {"received": False, "mode": "fail_400", "error": "Simulated non-retryable 400 error"}

    return {
        "received": True,
        "mode": "ok",
        "bytes": len(body),
        "signature_present": bool(x_queueforge_signature),
        "timestamp": x_queueforge_timestamp,
        "delivery_id": x_queueforge_delivery_id,
    }


@app.post("/webhook/verify-hmac")
async def verify_hmac_webhook(
    request: Request,
    secret: str,
    x_queueforge_signature: str | None = Header(default=None),
    x_queueforge_timestamp: str | None = Header(default=None),
) -> dict[str, object]:
    """Verify an incoming webhook's HMAC-SHA256 signature against ``secret``."""
    if not x_queueforge_signature or not x_queueforge_timestamp:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-QueueForge-Signature or X-QueueForge-Timestamp header.",
        )

    body = await request.body()
    signed_content = x_queueforge_timestamp.encode("utf-8") + b"." + body
    expected_digest = hmac.new(secret.encode("utf-8"), signed_content, hashlib.sha256).hexdigest()
    expected = f"v1={expected_digest}"

    if not hmac.compare_digest(expected, x_queueforge_signature):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid HMAC signature.",
        )

    return {"verified": True, "timestamp": x_queueforge_timestamp, "bytes": len(body)}
