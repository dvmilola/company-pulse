from typing import Any

from pydantic import BaseModel, Field


class SourceInfo(BaseModel):
    name: str
    source_type: str
    geographic_coverage: str
    licence: str
    attribution: str
    rate_limit_notes: str


class SearchHit(BaseModel):
    external_id: str
    name: str
    description: str | None = None


class RawRecord(BaseModel):
    external_id: str
    payload: dict[str, Any]
    extras: dict[str, Any] = Field(default_factory=dict)


class NormalizedCompany(BaseModel):
    external_id: str
    name: str
    normalized_name: str | None = None
    aliases: list[str] = Field(default_factory=list)
    description: str | None = None
    website_url: str | None = None
    primary_domain: str | None = None
    country_code: str | None = None
    founded_year: int | None = None
    company_status: str | None = None
    entity_type: str | None = None
    source_version: str | None = None
    identifiers: dict[str, str] = Field(default_factory=dict)
    industries: list[str] = Field(default_factory=list)
    products: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    headquarters_location: str | None = None


class DiscoverPage(BaseModel):
    external_ids: list[str]
    next_cursor: dict[str, object] = Field(default_factory=dict)
    exhausted: bool = False
    mode: str = "discover"


class BulkPage(BaseModel):
    records: list[RawRecord]
    next_cursor: dict[str, object] = Field(default_factory=dict)
    exhausted: bool = False
