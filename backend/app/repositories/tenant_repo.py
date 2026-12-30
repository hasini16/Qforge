"""Database repository for Tenant entities."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Tenant


class TenantRepository:
    """Encapsulates all SQL queries against the ``tenants`` table."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, tenant_id: uuid.UUID) -> Tenant | None:
        """Fetch tenant by UUID."""
        stmt = select(Tenant).where(Tenant.id == tenant_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> Tenant | None:
        """Fetch tenant by normalized lowercase email."""
        stmt = select(Tenant).where(Tenant.email == email.lower())
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_api_key_hash(self, api_key_hash: str) -> Tenant | None:
        """Fetch tenant matching a hashed API key."""
        stmt = select(Tenant).where(Tenant.api_key_hash == api_key_hash)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(
        self,
        email: str,
        password_hash: str,
        webhook_secret: str,
    ) -> Tenant:
        """Insert and flush a new tenant record."""
        tenant = Tenant(
            email=email.lower(),
            password_hash=password_hash,
            webhook_secret=webhook_secret,
        )
        self._session.add(tenant)
        await self._session.commit()
        await self._session.refresh(tenant)
        return tenant

    async def rotate_api_key(
        self,
        tenant: Tenant,
        api_key_hash: str,
        api_key_prefix: str,
    ) -> Tenant:
        """Persist a rotated API key hash and prefix for a tenant."""
        tenant.api_key_hash = api_key_hash
        tenant.api_key_prefix = api_key_prefix
        await self._session.commit()
        await self._session.refresh(tenant)
        return tenant
