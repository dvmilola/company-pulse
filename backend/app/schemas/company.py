from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class CompanyListItem(BaseModel):
    id: UUID
    canonical_name: str
    primary_domain: str | None
    country_code: str | None
    company_status: str | None
    entity_type: str
    updated_at: datetime

    model_config = {"from_attributes": True}


class CompanyPage(BaseModel):
    items: list[CompanyListItem]
    total: int
    page: int
    page_size: int


class IdentifierOut(BaseModel):
    identifier_type: str
    identifier_value: str
    verified_status: str

    model_config = {"from_attributes": True}


class DomainOut(BaseModel):
    domain: str
    verification_status: str

    model_config = {"from_attributes": True}


class IndustryOut(BaseModel):
    taxonomy: str
    industry_name: str
    assignment_method: str

    model_config = {"from_attributes": True}


class AliasOut(BaseModel):
    alias: str
    normalized_alias: str

    model_config = {"from_attributes": True}


class ProductOut(BaseModel):
    product_name: str
    assignment_method: str

    model_config = {"from_attributes": True}


class TechnologyOut(BaseModel):
    technology_name: str
    assignment_method: str

    model_config = {"from_attributes": True}


class RelationshipOut(BaseModel):
    relationship_type: str
    related_lei: str
    related_company_id: UUID | None

    model_config = {"from_attributes": True}


class CompanyDetail(BaseModel):
    id: UUID
    canonical_name: str
    normalized_name: str
    description: str | None
    website_url: str | None
    primary_domain: str | None
    country_code: str | None
    headquarters_location: str | None
    founded_year: int | None
    company_status: str | None
    entity_type: str
    created_at: datetime
    updated_at: datetime
    identifiers: list[IdentifierOut] = Field(default_factory=list)
    domains: list[DomainOut] = Field(default_factory=list)
    industries: list[IndustryOut] = Field(default_factory=list)
    aliases: list[AliasOut] = Field(default_factory=list)
    products: list[ProductOut] = Field(default_factory=list)
    technologies: list[TechnologyOut] = Field(default_factory=list)
    relationships: list[RelationshipOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class SourceRecordOut(BaseModel):
    id: UUID
    source_name: str
    external_id: str
    collected_at: datetime
    payload_hash: str
    normalized_payload: dict[str, object] | None

    model_config = {"from_attributes": True}
