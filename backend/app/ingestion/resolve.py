from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.base.schemas import NormalizedCompany
from app.models.company_identifier import CompanyIdentifier
from app.models.company_source_record import CompanySourceRecord
from app.models.data_source import DataSource


def find_existing_company_id(
    db: Session,
    source: DataSource,
    record_external_id: str,
    normalized: NormalizedCompany,
) -> UUID | None:
    existing = db.scalar(
        select(CompanySourceRecord).where(
            CompanySourceRecord.data_source_id == source.id,
            CompanySourceRecord.external_id == record_external_id,
        )
    )
    if existing is not None and existing.company_id is not None:
        return existing.company_id

    for identifier_type, identifier_value in normalized.identifiers.items():
        match = db.scalar(
            select(CompanyIdentifier).where(
                CompanyIdentifier.identifier_type == identifier_type,
                CompanyIdentifier.identifier_value == identifier_value,
            )
        )
        if match is not None:
            return match.company_id

    # Domain matches stay unlinked until the domain is verified.
    return None
