"""Pydantic schemas for Dead-Letter Queue (DLQ) listing and replay endpoints."""

import uuid

from pydantic import BaseModel, Field

from app.schemas.job import JobResponse


class DlqListResponse(BaseModel):
    """Paginated Dead-Letter Queue response."""

    items: list[JobResponse]
    total: int
    limit: int
    offset: int


class DlqReplayBatchRequest(BaseModel):
    """Request body for replaying multiple DEAD jobs atomically."""

    job_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)


class DlqReplayBatchResponse(BaseModel):
    """Result summary for a batch DLQ replay operation."""

    replayed_count: int
    replayed_ids: list[uuid.UUID]
    skipped_ids: list[uuid.UUID]
