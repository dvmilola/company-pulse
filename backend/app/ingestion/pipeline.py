from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.base.schemas import NormalizedCompany, RawRecord
from app.ingestion.normalize import normalize_name, payload_hash
from app.ingestion.resolve import find_existing_company_id, record_duplicate_candidates
from app.models.company import Company
from app.models.company_alias import CompanyAlias
from app.models.company_domain import CompanyDomain
from app.models.company_field_fact import CompanyFieldFact
from app.models.company_identifier import CompanyIdentifier
from app.models.company_industry import CompanyIndustry
from app.models.company_product import CompanyProduct
from app.models.company_relationship import CompanyRelationship
from app.models.company_source_observation import CompanySourceObservation
from app.models.company_source_record import CompanySourceRecord
from app.models.company_technology import CompanyTechnology
from app.models.data_source import DataSource
from app.models.ingestion_job import IngestionJob
from app.models.ingestion_job_log import IngestionJobLog

ALLOWED_ENTITY_TYPES = {
    "legal_entity",
    "operating_company",
    "technology_organisation",
    "unknown",
}


def log_job(
    db: Session,
    job: IngestionJob,
    message: str,
    severity: str = "info",
    extra: dict[str, object] | None = None,
) -> None:
    db.add(
        IngestionJobLog(
            job_id=job.id,
            severity=severity,
            message=message,
            extra=extra,
        )
    )


def ingest_record(
    db: Session,
    source: DataSource,
    record: RawRecord,
    normalized: NormalizedCompany,
    job: IngestionJob | None = None,
) -> Company:
    digest = payload_hash(record.payload)
    now = datetime.now(UTC)
    source_record = db.scalar(
        select(CompanySourceRecord).where(
            CompanySourceRecord.data_source_id == source.id,
            CompanySourceRecord.external_id == record.external_id,
        )
    )

    if source_record is None:
        source_record = CompanySourceRecord(
            data_source_id=source.id,
            external_id=record.external_id,
            raw_payload=record.payload,
            normalized_payload=normalized.model_dump(),
            payload_hash=digest,
            collected_at=now,
            ingestion_job_id=job.id if job else None,
        )
        db.add(source_record)
        db.flush()

    observation = db.scalar(
        select(CompanySourceObservation).where(
            CompanySourceObservation.source_record_id == source_record.id,
            CompanySourceObservation.payload_hash == digest,
        )
    )
    reused_observation = observation is not None
    if observation is None:
        observation = CompanySourceObservation(
            source_record_id=source_record.id,
            source_version=normalized.source_version,
            payload_hash=digest,
            observed_at=now,
            raw_payload=record.payload,
            normalized_payload=normalized.model_dump(),
            ingestion_job_id=job.id if job else None,
        )
        db.add(observation)
        db.flush()
        source_record.raw_payload = record.payload
        source_record.normalized_payload = normalized.model_dump()
        source_record.payload_hash = digest
        source_record.collected_at = now
        source_record.ingestion_job_id = job.id if job else source_record.ingestion_job_id

    if reused_observation and source_record.company_id is not None:
        company = db.get(Company, source_record.company_id)
        if company is None:
            raise RuntimeError("source record points at a missing company")
        return company

    company_id = find_existing_company_id(
        db, source, record.external_id, normalized
    )
    before: dict[str, str | None] = {}
    created_company = company_id is None
    if created_company:
        company = _create_company(normalized, record)
        db.add(company)
        db.flush()
    else:
        company = db.get(Company, company_id)
        if company is None:
            raise RuntimeError("matched company id does not exist")
        before = {
            field_name: _canonical_field_value(company, field_name)
            for field_name in _observed_fields(normalized, record)
        }
        _fill_blank_fields(company, normalized, record)

    source_record.company_id = company.id
    source_record.latest_observation_id = observation.id
    _record_field_facts(
        db,
        company,
        observation,
        normalized,
        record,
        created_company=created_company,
        before=before,
    )
    _upsert_identifiers(db, company.id, source_record.id, normalized)
    _upsert_domain(db, company.id, source_record.id, normalized)
    _upsert_industries(db, company.id, source, normalized)
    _upsert_aliases(db, company.id, source_record.id, normalized)
    _upsert_named_values(
        db,
        CompanyProduct,
        company.id,
        source_record.id,
        normalized.products,
        "product_name",
    )
    _upsert_named_values(
        db,
        CompanyTechnology,
        company.id,
        source_record.id,
        normalized.technologies,
        "technology_name",
    )
    record_duplicate_candidates(db, company, normalized)
    _upsert_relationships(db, company, observation, record)
    _link_pending_parents(db, company, normalized)
    db.flush()
    return company


def _create_company(normalized: NormalizedCompany, record: RawRecord) -> Company:
    mapped = record.extras.get("mapped") or {}
    headquarters = normalized.headquarters_location or mapped.get("headquarters_location")
    entity_type = _entity_type(normalized.entity_type)
    return Company(
        canonical_name=normalized.name,
        normalized_name=normalized.normalized_name or normalized.name.lower(),
        description=normalized.description,
        website_url=normalized.website_url,
        primary_domain=normalized.primary_domain,
        country_code=normalized.country_code,
        headquarters_location=headquarters,
        founded_year=normalized.founded_year,
        company_status=normalized.company_status,
        entity_type=entity_type,
    )


def _fill_blank_fields(
    company: Company,
    normalized: NormalizedCompany,
    record: RawRecord,
) -> None:
    mapped = record.extras.get("mapped") or {}
    headquarters = normalized.headquarters_location or mapped.get("headquarters_location")
    if not company.description and normalized.description:
        company.description = normalized.description
    if not company.website_url and normalized.website_url:
        company.website_url = normalized.website_url
    if not company.primary_domain and normalized.primary_domain:
        company.primary_domain = normalized.primary_domain
    if not company.country_code and normalized.country_code:
        company.country_code = normalized.country_code
    if not company.headquarters_location and headquarters:
        company.headquarters_location = headquarters
    if company.founded_year is None and normalized.founded_year is not None:
        company.founded_year = normalized.founded_year
    if not company.company_status and normalized.company_status:
        company.company_status = normalized.company_status
    entity_type = _entity_type(normalized.entity_type)
    if company.entity_type == "unknown" and entity_type != "unknown":
        company.entity_type = entity_type


def _entity_type(value: str | None) -> str:
    if value in ALLOWED_ENTITY_TYPES:
        return value
    return "unknown"


def _observed_fields(
    normalized: NormalizedCompany, record: RawRecord
) -> dict[str, str]:
    mapped = record.extras.get("mapped") or {}
    headquarters = normalized.headquarters_location or mapped.get("headquarters_location")
    raw: dict[str, object] = {
        "canonical_name": normalized.name,
        "description": normalized.description,
        "website_url": normalized.website_url,
        "primary_domain": normalized.primary_domain,
        "country_code": normalized.country_code,
        "headquarters_location": headquarters,
        "founded_year": normalized.founded_year,
        "company_status": normalized.company_status,
        "entity_type": normalized.entity_type,
        "direct_parent_lei": record.extras.get("direct_parent_lei"),
        "ultimate_parent_lei": record.extras.get("ultimate_parent_lei"),
    }
    observed: dict[str, str] = {}
    for field_name, value in raw.items():
        if value is None or value == "":
            continue
        observed[field_name] = str(value)
    return observed


def _canonical_field_value(company: Company, field_name: str) -> str | None:
    value = getattr(company, field_name, None)
    if value is None or value == "":
        return None
    if field_name == "entity_type" and value == "unknown":
        return None
    return str(value)


def _record_field_facts(
    db: Session,
    company: Company,
    observation: CompanySourceObservation,
    normalized: NormalizedCompany,
    record: RawRecord,
    created_company: bool,
    before: dict[str, str | None],
) -> None:
    for field_name, value in _observed_fields(normalized, record).items():
        existing = db.scalar(
            select(CompanyFieldFact).where(
                CompanyFieldFact.company_id == company.id,
                CompanyFieldFact.field_name == field_name,
                CompanyFieldFact.observation_id == observation.id,
            )
        )
        if existing is not None:
            continue
        previous = before.get(field_name)
        if created_company:
            status = "canonical"
        elif previous is None:
            status = "fill"
        elif previous == value:
            status = "match"
        else:
            status = "conflict"
        db.add(
            CompanyFieldFact(
                company_id=company.id,
                field_name=field_name,
                value=value,
                observation_id=observation.id,
                conflict_status=status,
                observed_at=observation.observed_at,
            )
        )




def _upsert_relationships(
    db: Session,
    company: Company,
    observation: CompanySourceObservation,
    record: RawRecord,
) -> None:
    child_lei = str(record.external_id)
    pairs = (
        ("direct_parent", record.extras.get("direct_parent_lei")),
        ("ultimate_parent", record.extras.get("ultimate_parent_lei")),
    )
    for relationship_type, related_lei in pairs:
        if not isinstance(related_lei, str) or not related_lei.strip():
            continue
        lei = related_lei.strip().upper()
        if child_lei and lei == str(child_lei).upper():
            continue
        existing = db.scalar(
            select(CompanyRelationship).where(
                CompanyRelationship.company_id == company.id,
                CompanyRelationship.relationship_type == relationship_type,
                CompanyRelationship.related_lei == lei,
                CompanyRelationship.observation_id == observation.id,
            )
        )
        if existing is not None:
            continue
        parent = db.scalar(
            select(CompanyIdentifier).where(
                CompanyIdentifier.identifier_type == "lei",
                CompanyIdentifier.identifier_value == lei,
            )
        )
        db.add(
            CompanyRelationship(
                company_id=company.id,
                related_company_id=parent.company_id if parent is not None else None,
                related_lei=lei,
                relationship_type=relationship_type,
                observation_id=observation.id,
                observed_at=observation.observed_at,
            )
        )


def _link_pending_parents(
    db: Session, company: Company, normalized: NormalizedCompany
) -> None:
    lei = normalized.identifiers.get("lei")
    if not lei:
        return
    pending = db.scalars(
        select(CompanyRelationship).where(
            CompanyRelationship.related_lei == lei,
            CompanyRelationship.related_company_id.is_(None),
        )
    ).all()
    for row in pending:
        if row.company_id == company.id:
            continue
        row.related_company_id = company.id


def _upsert_identifiers(
    db: Session,
    company_id: UUID,
    source_record_id: UUID,
    normalized: NormalizedCompany,
) -> None:
    for identifier_type, identifier_value in normalized.identifiers.items():
        existing = db.scalar(
            select(CompanyIdentifier).where(
                CompanyIdentifier.identifier_type == identifier_type,
                CompanyIdentifier.identifier_value == identifier_value,
            )
        )
        if existing is None:
            db.add(
                CompanyIdentifier(
                    company_id=company_id,
                    identifier_type=identifier_type,
                    identifier_value=identifier_value,
                    source_record_id=source_record_id,
                    verified_status="source",
                )
            )


def _upsert_domain(
    db: Session,
    company_id: UUID,
    source_record_id: UUID,
    normalized: NormalizedCompany,
) -> None:
    if not normalized.primary_domain:
        return
    existing = db.scalar(
        select(CompanyDomain).where(
            CompanyDomain.company_id == company_id,
            CompanyDomain.domain == normalized.primary_domain,
        )
    )
    if existing is None:
        db.add(
            CompanyDomain(
                company_id=company_id,
                domain=normalized.primary_domain,
                verification_status="unverified",
                source_record_id=source_record_id,
            )
        )


def _upsert_industries(
    db: Session,
    company_id: UUID,
    source: DataSource,
    normalized: NormalizedCompany,
) -> None:
    for industry_name in normalized.industries:
        existing = db.scalar(
            select(CompanyIndustry).where(
                CompanyIndustry.company_id == company_id,
                CompanyIndustry.industry_name == industry_name,
                CompanyIndustry.assignment_method == "source",
            )
        )
        if existing is None:
            db.add(
                CompanyIndustry(
                    company_id=company_id,
                    taxonomy=source.name,
                    industry_name=industry_name,
                    assignment_method="source",
                )
            )


def _upsert_aliases(
    db: Session,
    company_id: UUID,
    source_record_id: UUID,
    normalized: NormalizedCompany,
) -> None:
    for alias in normalized.aliases:
        cleaned = alias.strip()
        if not cleaned:
            continue
        normalized_alias = normalize_name(cleaned) or cleaned.lower()
        existing = db.scalar(
            select(CompanyAlias).where(
                CompanyAlias.company_id == company_id,
                CompanyAlias.normalized_alias == normalized_alias,
            )
        )
        if existing is None:
            db.add(
                CompanyAlias(
                    company_id=company_id,
                    alias=cleaned,
                    normalized_alias=normalized_alias,
                    source_record_id=source_record_id,
                )
            )


def _upsert_named_values(
    db: Session,
    model: type[CompanyProduct] | type[CompanyTechnology],
    company_id: UUID,
    source_record_id: UUID,
    values: list[str],
    name_field: str,
) -> None:
    for value in values:
        cleaned = value.strip()
        if not cleaned:
            continue
        existing = db.scalar(
            select(model).where(
                model.company_id == company_id,
                getattr(model, name_field) == cleaned,
                model.assignment_method == "source",
            )
        )
        if existing is None:
            db.add(
                model(
                    company_id=company_id,
                    source_record_id=source_record_id,
                    assignment_method="source",
                    **{name_field: cleaned},
                )
            )
