from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class DiscoveryRunCreate(BaseModel):
    source: str
    entity_class: str
    country_codes: list[str] = Field(default_factory=list)
    country_quotas: dict[str, int] = Field(default_factory=dict)
    regional_targets: dict[str, int] = Field(default_factory=dict)
    query: str | None = None
    max_records: int = 25
    page_size: int = 25


class DiscoveryIngestRequest(BaseModel):
    limit: int = 25


class DiscoveryRunOut(BaseModel):
    id: UUID
    source_name: str
    job_type: str
    status: str
    scope: dict[str, Any]
    cursor_state: dict[str, Any]
    max_records: int
    examined: int
    eligible: int
    staged: int
    queued_for_ingest: int
    ingested: int
    skipped: int
    failed: int
    result_counts: dict[str, Any]
    pinned_file_version: str | None
    error_summary: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DiscoveryCandidateOut(BaseModel):
    id: UUID
    source_name: str
    external_id: str
    country_code: str | None
    priority: int
    status: str
    skip_reason: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
