"""Shared Redis-backed per-host circuit breaker for webhook delivery."""

import enum
import time
from dataclasses import dataclass

from redis.asyncio import Redis

from app.core.metrics import CIRCUIT_BREAKER_STATE


class CircuitState(str, enum.Enum):
    """Circuit breaker states shared across all worker replicas."""

    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


STATE_GAUGE_MAP: dict[CircuitState, int] = {
    CircuitState.CLOSED: 0,
    CircuitState.OPEN: 1,
    CircuitState.HALF_OPEN: 2,
}


@dataclass(frozen=True, slots=True)
class CircuitSnapshot:
    """Point-in-time state of a host circuit breaker."""

    host: str
    state: CircuitState
    failure_count: int
    opened_at: float | None
    recovery_timeout_sec: int


class RedisCircuitBreaker:
    """Distributed circuit breaker persisted in Redis hashes.

    Transitions:
    - ``CLOSED`` -> ``OPEN`` after ``failure_threshold`` consecutive failures.
    - ``OPEN`` -> ``HALF_OPEN`` once ``recovery_timeout_sec`` has elapsed.
    - ``HALF_OPEN`` -> ``CLOSED`` on probe success, or ``OPEN`` on probe failure.
    """

    def __init__(
        self,
        redis: Redis,
        failure_threshold: int = 5,
        recovery_timeout_sec: int = 30,
        key_prefix: str = "queueforge:cb",
    ) -> None:
        self._redis = redis
        self._failure_threshold = failure_threshold
        self._recovery_timeout_sec = recovery_timeout_sec
        self._key_prefix = key_prefix

    def _key(self, host: str) -> str:
        return f"{self._key_prefix}:{host}"

    def _hosts_set_key(self) -> str:
        return f"{self._key_prefix}:hosts"

    async def get_state(self, host: str, now: float | None = None) -> CircuitSnapshot:
        """Read current circuit state, auto-promoting expired OPEN to HALF_OPEN."""
        current = time.time() if now is None else now
        raw = await self._redis.hgetall(self._key(host))
        if not raw:
            return CircuitSnapshot(
                host=host,
                state=CircuitState.CLOSED,
                failure_count=0,
                opened_at=None,
                recovery_timeout_sec=self._recovery_timeout_sec,
            )

        state_str = raw.get("state", CircuitState.CLOSED.value)
        if isinstance(state_str, bytes):
            state_str = state_str.decode("utf-8")
        state = CircuitState(state_str)

        failures_raw = raw.get("failures", 0)
        failure_count = int(failures_raw.decode("utf-8") if isinstance(failures_raw, bytes) else failures_raw)

        opened_raw = raw.get("opened_at")
        opened_at = (
            float(opened_raw.decode("utf-8") if isinstance(opened_raw, bytes) else opened_raw)
            if opened_raw
            else None
        )

        if state == CircuitState.OPEN and opened_at is not None:
            if (current - opened_at) >= self._recovery_timeout_sec:
                state = CircuitState.HALF_OPEN
                await self._redis.hset(self._key(host), mapping={"state": state.value})
                CIRCUIT_BREAKER_STATE.labels(host=host).set(STATE_GAUGE_MAP[state])

        return CircuitSnapshot(
            host=host,
            state=state,
            failure_count=failure_count,
            opened_at=opened_at,
            recovery_timeout_sec=self._recovery_timeout_sec,
        )

    async def allow_request(self, host: str, now: float | None = None) -> bool:
        """Return True if outbound delivery to ``host`` is allowed."""
        snapshot = await self.get_state(host, now=now)
        return snapshot.state in (CircuitState.CLOSED, CircuitState.HALF_OPEN)

    async def record_success(self, host: str) -> CircuitState:
        """Record a successful delivery and reset circuit to CLOSED."""
        key = self._key(host)
        await self._redis.sadd(self._hosts_set_key(), host)
        await self._redis.hset(
            key,
            mapping={"state": CircuitState.CLOSED.value, "failures": 0, "opened_at": ""},
        )
        await self._redis.expire(key, self._recovery_timeout_sec * 10)
        CIRCUIT_BREAKER_STATE.labels(host=host).set(STATE_GAUGE_MAP[CircuitState.CLOSED])
        return CircuitState.CLOSED

    async def record_failure(self, host: str, now: float | None = None) -> tuple[CircuitState, CircuitState]:
        """Record a retryable failure and return ``(previous_state, new_state)``."""
        current = time.time() if now is None else now
        snapshot = await self.get_state(host, now=current)
        prev_state = snapshot.state
        key = self._key(host)
        await self._redis.sadd(self._hosts_set_key(), host)

        if prev_state == CircuitState.HALF_OPEN:
            new_state = CircuitState.OPEN
            await self._redis.hset(
                key,
                mapping={
                    "state": new_state.value,
                    "failures": snapshot.failure_count + 1,
                    "opened_at": str(current),
                },
            )
            await self._redis.expire(key, self._recovery_timeout_sec * 10)
            CIRCUIT_BREAKER_STATE.labels(host=host).set(STATE_GAUGE_MAP[new_state])
            return prev_state, new_state

        new_failures = snapshot.failure_count + 1
        if new_failures >= self._failure_threshold:
            new_state = CircuitState.OPEN
            await self._redis.hset(
                key,
                mapping={
                    "state": new_state.value,
                    "failures": new_failures,
                    "opened_at": str(current),
                },
            )
        else:
            new_state = CircuitState.CLOSED
            await self._redis.hset(
                key,
                mapping={"state": new_state.value, "failures": new_failures},
            )

        await self._redis.expire(key, self._recovery_timeout_sec * 10)
        CIRCUIT_BREAKER_STATE.labels(host=host).set(STATE_GAUGE_MAP[new_state])
        return prev_state, new_state

    async def list_all(self) -> list[CircuitSnapshot]:
        """Return snapshots for all tracked webhook hosts."""
        raw_hosts = await self._redis.smembers(self._hosts_set_key())
        hosts = sorted(h.decode("utf-8") if isinstance(h, bytes) else str(h) for h in raw_hosts)
        return [await self.get_state(host) for host in hosts]
