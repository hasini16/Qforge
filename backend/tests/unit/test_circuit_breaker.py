"""Unit tests for shared Redis per-host circuit breaker state transitions."""

import pytest
import fakeredis.aioredis

from app.core.circuit_breaker import CircuitState, RedisCircuitBreaker


@pytest.mark.asyncio
async def test_circuit_breaker_closed_open_half_open_closed() -> None:
    redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    cb = RedisCircuitBreaker(redis=redis, failure_threshold=3, recovery_timeout_sec=30)
    host = "hooks.example.com"

    assert await cb.allow_request(host, now=100.0)

    # First two failures keep circuit CLOSED
    _, s1 = await cb.record_failure(host, now=100.0)
    _, s2 = await cb.record_failure(host, now=101.0)
    assert s1 == CircuitState.CLOSED
    assert s2 == CircuitState.CLOSED

    # Third failure opens circuit
    prev, s3 = await cb.record_failure(host, now=102.0)
    assert prev == CircuitState.CLOSED
    assert s3 == CircuitState.OPEN
    assert not await cb.allow_request(host, now=110.0)

    # After recovery timeout, circuit moves to HALF_OPEN and permits probe
    assert await cb.allow_request(host, now=135.0)
    snap = await cb.get_state(host, now=135.0)
    assert snap.state == CircuitState.HALF_OPEN

    # Probe failure re-opens circuit
    prev_f, s_reopen = await cb.record_failure(host, now=136.0)
    assert prev_f == CircuitState.HALF_OPEN
    assert s_reopen == CircuitState.OPEN

    # Next recovery probe succeeds and closes circuit
    assert await cb.allow_request(host, now=170.0)
    final_state = await cb.record_success(host)
    assert final_state == CircuitState.CLOSED

    await redis.aclose()
