"""Business logic for tenant registration, authentication, and API key rotation."""

from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    create_access_token,
    generate_api_key,
    generate_webhook_secret,
    hash_password,
    verify_password,
)
from app.db.models import Tenant
from app.repositories.tenant_repo import TenantRepository


class AuthError(Exception):
    """Raised when registration or authentication fails."""


class AuthService:
    """Handles tenant onboarding, login, and API key lifecycle."""

    def __init__(self, session: AsyncSession) -> None:
        self._repo = TenantRepository(session)

    async def register(self, email: str, password: str) -> tuple[Tenant, str, str]:
        """Register a new tenant and return ``(tenant, access_token, webhook_secret)``."""
        existing = await self._repo.get_by_email(email)
        if existing is not None:
            raise AuthError("An account with this email already exists.")

        password_hash = hash_password(password)
        webhook_secret = generate_webhook_secret()
        tenant = await self._repo.create(
            email=email,
            password_hash=password_hash,
            webhook_secret=webhook_secret,
        )
        token = create_access_token(tenant.id, tenant.email)
        return tenant, token, webhook_secret

    async def login(self, email: str, password: str) -> tuple[Tenant, str]:
        """Authenticate a tenant by email and password."""
        tenant = await self._repo.get_by_email(email)
        if tenant is None or not verify_password(password, tenant.password_hash):
            raise AuthError("Invalid email or password.")
        token = create_access_token(tenant.id, tenant.email)
        return tenant, token

    async def rotate_api_key(self, tenant: Tenant) -> tuple[str, str, datetime]:
        """Generate and persist a new API key, invalidating any previous key."""
        plaintext, key_hash, prefix = generate_api_key()
        await self._repo.rotate_api_key(tenant, key_hash, prefix)
        return plaintext, prefix, datetime.now(timezone.utc)
