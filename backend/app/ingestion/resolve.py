from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.base.schemas import NormalizedCompany
from app.ingestion.normalize import normalize_name
from app.models.company import Company
from app.models.company_alias import CompanyAlias
from app.models.company_domain import CompanyDomain
from app.models.company_identifier import CompanyIdentifier
from app.models.company_source_record import CompanySourceRecord
from app.models.data_source import DataSource
from app.models.duplicate_candidate import DuplicateCandidate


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


def record_duplicate_candidates(
    db: Session,
    company: Company,
    normalized: NormalizedCompany,
) -> None:
    candidates: list[tuple[UUID, str, dict[str, object]]] = []

    if normalized.primary_domain:
        domain_matches = db.scalars(
            select(CompanyDomain).where(
                CompanyDomain.domain == normalized.primary_domain,
                CompanyDomain.verification_status == "verified",
                CompanyDomain.company_id != company.id,
            )
        ).all()
        for domain_row in domain_matches:
            candidates.append(
                (
                    domain_row.company_id,
                    "verified_domain",
                    {"domain": normalized.primary_domain},
                )
            )

    if company.normalized_name and company.country_code:
        name_matches = db.scalars(
            select(Company).where(
                Company.id != company.id,
                Company.normalized_name == company.normalized_name,
                Company.country_code == company.country_code,
            )
        ).all()
        for name_row in name_matches:
            candidates.append(
                (
                    name_row.id,
                    "name_and_country",
                    {
                        "normalized_name": company.normalized_name,
                        "country_code": company.country_code,
                    },
                )
            )

    aliases = [alias for alias in normalized.aliases if alias.strip()]
    if company.normalized_name:
        aliases.append(company.canonical_name)
    if aliases and company.country_code:
        normalized_aliases = {
            normalize_name(alias) or alias.strip().lower() for alias in aliases
        }
        alias_matches = db.scalars(
            select(CompanyAlias).where(
                CompanyAlias.company_id != company.id,
                CompanyAlias.normalized_alias.in_(normalized_aliases),
            )
        ).all()
        for alias_row in alias_matches:
            other = db.get(Company, alias_row.company_id)
            if other is None or other.country_code != company.country_code:
                continue
            candidates.append(
                (
                    other.id,
                    "alias_and_country",
                    {
                        "normalized_alias": alias_row.normalized_alias,
                        "country_code": company.country_code,
                    },
                )
            )

    for other_id, reason, evidence in candidates:
        _upsert_candidate(db, company.id, other_id, reason, evidence)


def _upsert_candidate(
    db: Session,
    left_id: UUID,
    right_id: UUID,
    reason: str,
    evidence: dict[str, object],
) -> None:
    if left_id == right_id:
        return
    ordered = sorted((left_id, right_id), key=str)
    existing = db.scalar(
        select(DuplicateCandidate).where(
            DuplicateCandidate.left_company_id == ordered[0],
            DuplicateCandidate.right_company_id == ordered[1],
            DuplicateCandidate.reason == reason,
        )
    )
    if existing is None:
        db.add(
            DuplicateCandidate(
                left_company_id=ordered[0],
                right_company_id=ordered[1],
                reason=reason,
                evidence=evidence,
                status="pending",
            )
        )
