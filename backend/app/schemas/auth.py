"""Pydantic schemas for authentication, tenant profiles, and API keys."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    """Payload for tenant registration."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    """Payload for tenant login."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TenantResponse(BaseModel):
    """Public tenant profile."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    api_key_prefix: str | None = None
    created_at: datetime


class AuthTokenResponse(BaseModel):
    """JWT access token response returned after login or registration."""

    access_token: str
    token_type: str = "bearer"
    tenant: TenantResponse
    webhook_secret: str | None = None


class ApiKeyResponse(BaseModel):
    """Response returned once when generating or rotating an API key."""

    api_key: str
    api_key_prefix: str
    rotated_at: datetime
