"""Authentication and API key management routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_tenant
from app.db.models import Tenant
from app.db.session import get_db_session
from app.schemas.auth import (
    ApiKeyResponse,
    AuthTokenResponse,
    LoginRequest,
    RegisterRequest,
    TenantResponse,
)
from app.services.auth_service import AuthError, AuthService

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    session: AsyncSession = Depends(get_db_session),
) -> AuthTokenResponse:
    """Create a new tenant account and return JWT + initial HMAC webhook secret."""
    service = AuthService(session)
    try:
        tenant, token, webhook_secret = await service.register(payload.email, payload.password)
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return AuthTokenResponse(
        access_token=token,
        tenant=TenantResponse.model_validate(tenant),
        webhook_secret=webhook_secret,
    )


@router.post("/login", response_model=AuthTokenResponse)
async def login(
    payload: LoginRequest,
    session: AsyncSession = Depends(get_db_session),
) -> AuthTokenResponse:
    """Authenticate an existing tenant and return a JWT access token."""
    service = AuthService(session)
    try:
        tenant, token = await service.login(payload.email, payload.password)
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    return AuthTokenResponse(
        access_token=token,
        tenant=TenantResponse.model_validate(tenant),
    )


@router.get("/me", response_model=TenantResponse)
async def me(tenant: Tenant = Depends(get_current_tenant)) -> TenantResponse:
    """Return the authenticated tenant profile."""
    return TenantResponse.model_validate(tenant)


@router.post("/api-key/rotate", response_model=ApiKeyResponse)
async def rotate_api_key(
    tenant: Tenant = Depends(get_current_tenant),
    session: AsyncSession = Depends(get_db_session),
) -> ApiKeyResponse:
    """Generate or rotate a programmatic API key (plaintext returned once)."""
    service = AuthService(session)
    plaintext, prefix, rotated_at = await service.rotate_api_key(tenant)
    return ApiKeyResponse(api_key=plaintext, api_key_prefix=prefix, rotated_at=rotated_at)
