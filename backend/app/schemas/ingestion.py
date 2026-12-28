from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class IngestionJobCreate(BaseModel):
    source: str
    job_type: str = "seed"
    qids: list[str] = Field(default_factory=list)
    limit: int = 10


class IngestionJobOut(BaseModel):
    id: UUID
    source_id: UUID
    job_type: str
    status: str
    started_at: datetime | None
    completed_at: datetime | None
    records_processed: int
    records_failed: int
    retry_count: int
    error_summary: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class IngestionJobLogOut(BaseModel):
    id: UUID
    severity: str
    message: str
    extra: dict[str, object] | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
