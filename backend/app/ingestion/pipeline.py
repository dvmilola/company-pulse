from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.base.schemas import NormalizedCompany, RawRecord
from app.ingestion.normalize import payload_hash
from app.ingestion.resolve import find_existing_company_id
from app.models.company import Company
from app.models.company_domain import CompanyDomain
from app.models.company_identifier import CompanyIdentifier
from app.models.company_industry import CompanyIndustry
from app.models.company_source_record import CompanySourceRecord
from app.models.data_source import DataSource
from app.models.ingestion_job import IngestionJob
from app.models.ingestion_job_log import IngestionJobLog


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
            ingestion_job_id=job.id if job else None,
        )
        db.add(source_record)
        db.flush()
    elif source_record.payload_hash == digest and source_record.company_id is not None:
        company = db.get(Company, source_record.company_id)
        if company is None:
            raise RuntimeError("source record points at a missing company")
        return company
    else:
        source_record.raw_payload = record.payload
        source_record.normalized_payload = normalized.model_dump()
        source_record.payload_hash = digest
        source_record.collected_at = datetime.now(UTC)
        source_record.ingestion_job_id = job.id if job else source_record.ingestion_job_id

    company_id = find_existing_company_id(
        db, source, record.external_id, normalized
    )
    if company_id is None:
        company = _create_company(normalized, record)
        db.add(company)
        db.flush()
    else:
        company = db.get(Company, company_id)
        if company is None:
            raise RuntimeError("matched company id does not exist")
        _fill_blank_fields(company, normalized, record)

    source_record.company_id = company.id
    _upsert_identifiers(db, company.id, source_record.id, normalized)
    _upsert_domain(db, company.id, source_record.id, normalized)
    _upsert_industries(db, company.id, source, normalized)
    db.flush()
    return company


def _create_company(normalized: NormalizedCompany, record: RawRecord) -> Company:
    mapped = record.extras.get("mapped") or {}
    return Company(
        canonical_name=normalized.name,
        normalized_name=normalized.normalized_name or normalized.name.lower(),
        description=normalized.description,
        website_url=normalized.website_url,
        primary_domain=normalized.primary_domain,
        country_code=normalized.country_code,
        headquarters_location=mapped.get("headquarters_location"),
        founded_year=normalized.founded_year,
        company_status=normalized.company_status,
    )


def _fill_blank_fields(
    company: Company,
    normalized: NormalizedCompany,
    record: RawRecord,
) -> None:
    mapped = record.extras.get("mapped") or {}
    if not company.description and normalized.description:
        company.description = normalized.description
    if not company.website_url and normalized.website_url:
        company.website_url = normalized.website_url
    if not company.primary_domain and normalized.primary_domain:
        company.primary_domain = normalized.primary_domain
    if not company.country_code and normalized.country_code:
        company.country_code = normalized.country_code
    if not company.headquarters_location and mapped.get("headquarters_location"):
        company.headquarters_location = mapped.get("headquarters_location")
    if company.founded_year is None and normalized.founded_year is not None:
        company.founded_year = normalized.founded_year
    if not company.company_status and normalized.company_status:
        company.company_status = normalized.company_status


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
