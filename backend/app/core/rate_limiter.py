"""Atomic Redis-backed Token Bucket rate limiter using a Lua script."""

import time
from dataclasses import dataclass

from redis.asyncio import Redis

TOKEN_BUCKET_LUA = """
local key = KEYS[1]
local capacity = tonumber(ARGV[1])
local refill_rate = tonumber(ARGV[2])
local now = tonumber(ARGV[3])
local requested = tonumber(ARGV[4])

local data = redis.call('HMGET', key, 'tokens', 'last_refill')
local tokens = tonumber(data[1])
local last_refill = tonumber(data[2])

if tokens == nil or last_refill == nil then
    tokens = capacity
    last_refill = now
end

local elapsed = math.max(0, now - last_refill)
tokens = math.min(capacity, tokens + (elapsed * refill_rate))

local allowed = 0
local retry_after = 0

if tokens >= requested then
    tokens = tokens - requested
    allowed = 1
else
    local needed = requested - tokens
    if refill_rate > 0 then
        retry_after = math.ceil(needed / refill_rate)
    else
        retry_after = 1
    end
end

redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
local ttl = math.max(10, math.ceil((capacity / math.max(refill_rate, 0.001)) * 2))
redis.call('EXPIRE', key, ttl)

return {allowed, math.floor(tokens), retry_after}
"""


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    """Result of a single token-bucket consume check."""

    allowed: bool
    limit: int
    remaining: int
    retry_after: int


class TokenBucketRateLimiter:
    """Per-tenant distributed token bucket rate limiter executed atomically in Redis."""

    def __init__(
        self,
        redis: Redis,
        capacity: int = 60,
        refill_per_sec: float = 20.0,
        key_prefix: str = "queueforge:ratelimit",
    ) -> None:
        self._redis = redis
        self._capacity = capacity
        self._refill_per_sec = refill_per_sec
        self._key_prefix = key_prefix
        self._script = self._redis.register_script(TOKEN_BUCKET_LUA)

    async def check(self, tenant_id: str, cost: int = 1) -> RateLimitResult:
        """Consume ``cost`` tokens for ``tenant_id`` and return quota headers."""
        key = f"{self._key_prefix}:{tenant_id}"
        now = time.time()
        raw = await self._script(
            keys=[key],
            args=[self._capacity, self._refill_per_sec, now, cost],
        )
        allowed = int(raw[0]) == 1
        remaining = max(0, int(raw[1]))
        retry_after = max(0, int(raw[2]))
        return RateLimitResult(
            allowed=allowed,
            limit=self._capacity,
            remaining=remaining,
            retry_after=retry_after,
        )
