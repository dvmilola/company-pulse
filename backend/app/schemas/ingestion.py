from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class IngestionJobCreate(BaseModel):
    source: str
    job_type: str = "seed"
    qids: list[str] = Field(default_factory=list)
    orgs: list[str] = Field(default_factory=list)
    company_numbers: list[str] = Field(default_factory=list)
    limit: int = 25
    offset: int | None = None
    page: int | None = None
    start_index: int | None = None
    q: str | None = None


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


class IngestionMetricsOut(BaseModel):
    companies_total: int
    companies_by_source: dict[str, int]
    percent_with_source_record: float
    percent_with_domain: float
    percent_with_country: float
    percent_with_industry: float
    percent_with_description: float
    percent_domains_unverified: float
    pending_duplicates: int
    jobs_failed: int
    jobs_with_retries: int
    note: str = "These figures describe imported rows. They are not a coverage claim."


class IngestionJobLogOut(BaseModel):
    id: UUID
    severity: str
    message: str
    extra: dict[str, object] | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
