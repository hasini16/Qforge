"""Integration test for atomic Redis Lua token bucket rate limiter."""

import fakeredis.aioredis
import pytest

from app.core.rate_limiter import TokenBucketRateLimiter


@pytest.mark.asyncio
async def test_token_bucket_enforces_capacity_and_retry_after() -> None:
    redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    limiter = TokenBucketRateLimiter(redis=redis, capacity=3, refill_per_sec=1.0)

    r1 = await limiter.check("tenant-1")
    r2 = await limiter.check("tenant-1")
    r3 = await limiter.check("tenant-1")
    r4 = await limiter.check("tenant-1")

    assert r1.allowed and r2.allowed and r3.allowed
    assert not r4.allowed
    assert r4.remaining == 0
    assert r4.retry_after >= 1

    # Separate tenant has independent bucket
    other = await limiter.check("tenant-2")
    assert other.allowed

    await redis.aclose()
