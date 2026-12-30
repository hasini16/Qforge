"""Pydantic schemas for job submission, inspection, and attempt logs."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.db.models import JobStatus


class JobCreateRequest(BaseModel):
    """Request body for submitting an immediate or delayed webhook job."""

    target_url: str = Field(min_length=8, max_length=2048)
    http_method: Literal["POST", "PUT", "PATCH"] = "POST"
    payload: dict[str, Any] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)
    priority: int = Field(default=5, ge=1, le=10)
    max_attempts: int = Field(default=5, ge=1, le=20)
    run_at: datetime | None = None
    delay_seconds: int | None = Field(default=None, ge=0, le=86400 * 30)

    @model_validator(mode="after")
    def validate_schedule(self) -> "JobCreateRequest":
        """Disallow specifying both run_at and delay_seconds simultaneously."""
        if self.run_at is not None and self.delay_seconds is not None:
            raise ValueError("Specify either 'run_at' or 'delay_seconds', not both.")
        return self


class JobResponse(BaseModel):
    """Serialized job record returned by API endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    idempotency_key: str
    target_url: str
    http_method: str
    payload: dict[str, Any]
    headers: dict[str, str]
    status: JobStatus
    priority: int
    max_attempts: int
    attempt_count: int
    scheduled_at: datetime
    locked_by: str | None = None
    locked_at: datetime | None = None
    lease_expires_at: datetime | None = None
    last_error: str | None = None
    last_http_status: int | None = None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None


class JobAttemptResponse(BaseModel):
    """Serialized delivery attempt audit entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_id: uuid.UUID
    attempt_number: int
    worker_id: str
    http_status: int | None = None
    duration_ms: int
    response_snippet: str | None = None
    error_message: str | None = None
    created_at: datetime


class JobListResponse(BaseModel):
    """Paginated list of jobs."""

    items: list[JobResponse]
    total: int
    limit: int
    offset: int


class QueueStatsResponse(BaseModel):
    """Aggregated status counts for the authenticated tenant."""

    pending: int
    processing: int
    succeeded: int
    dead: int
    cancelled: int
    total: int


class CircuitStatusResponse(BaseModel):
    """Current status of a per-host circuit breaker."""

    host: str
    state: str
    failure_count: int
    opened_at: float | None = None
    recovery_timeout_sec: int
