"""FastAPI dependencies for DB sessions, Redis clients, auth, and rate limiting."""

import uuid
from typing import Annotated

import jwt
from fastapi import Depends, Header, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.metrics import RATE_LIMIT_REJECTED_TOTAL
from app.core.rate_limiter import TokenBucketRateLimiter
from app.core.security import decode_access_token, hash_api_key
from app.db.models import Tenant
from app.db.session import get_db_session
from app.logging_config import tenant_id_var
from app.repositories.tenant_repo import TenantRepository

bearer_scheme = HTTPBearer(auto_error=False)


def get_redis(request: Request) -> Redis:
    """Return the shared Redis client stored on app state."""
    return request.app.state.redis  # type: ignore[no-any-return]


async def get_current_tenant(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
    session: AsyncSession = Depends(get_db_session),
) -> Tenant:
    """Authenticate tenant via Bearer JWT or programmatic ``X-API-Key`` header."""
    repo = TenantRepository(session)

    if x_api_key:
        tenant = await repo.get_by_api_key_hash(hash_api_key(x_api_key))
        if tenant is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API key.",
            )
        tenant_id_var.set(str(tenant.id))
        return tenant

    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials)
        tenant_id = uuid.UUID(str(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    tenant = await repo.get_by_id(tenant_id)
    if tenant is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tenant account no longer exists.",
        )

    tenant_id_var.set(str(tenant.id))
    return tenant


async def enforce_rate_limit(
    response: Response,
    tenant: Tenant = Depends(get_current_tenant),
    redis: Redis = Depends(get_redis),
) -> Tenant:
    """Enforce per-tenant atomic Redis token bucket rate limits."""
    settings = get_settings()
    limiter = TokenBucketRateLimiter(
        redis=redis,
        capacity=settings.RATE_LIMIT_CAPACITY,
        refill_per_sec=settings.RATE_LIMIT_REFILL_PER_SEC,
    )
    result = await limiter.check(str(tenant.id))

    response.headers["X-RateLimit-Limit"] = str(result.limit)
    response.headers["X-RateLimit-Remaining"] = str(result.remaining)

    if not result.allowed:
        RATE_LIMIT_REJECTED_TOTAL.labels(tenant_id=str(tenant.id)).inc()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Retry after cooldown.",
            headers={
                "Retry-After": str(result.retry_after),
                "X-RateLimit-Limit": str(result.limit),
                "X-RateLimit-Remaining": "0",
            },
        )
    return tenant
