from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.company import Company
from app.models.company_alias import CompanyAlias
from app.models.company_domain import CompanyDomain
from app.models.company_identifier import CompanyIdentifier
from app.models.company_industry import CompanyIndustry
from app.models.company_product import CompanyProduct
from app.models.company_source_record import CompanySourceRecord
from app.models.company_technology import CompanyTechnology
from app.models.duplicate_candidate import DuplicateCandidate
from app.models.user import User


def accept_duplicate(
    db: Session,
    candidate: DuplicateCandidate,
    keep_company_id: UUID,
    reviewer: User,
) -> Company:
    if candidate.status != "pending":
        raise ValueError("candidate is not pending")
    pair = {candidate.left_company_id, candidate.right_company_id}
    if keep_company_id not in pair:
        raise ValueError("keep_company_id must be one of the pair")
    drop_id = next(company_id for company_id in pair if company_id != keep_company_id)
    keep = db.get(Company, keep_company_id)
    drop = db.get(Company, drop_id)
    if keep is None or drop is None:
        raise ValueError("one of the companies is missing")

    _fill_blank_company(keep, drop)
    _reassign_source_records(db, drop_id, keep.id)
    _reassign_identifiers(db, drop_id, keep.id)
    _reassign_domains(db, drop_id, keep.id)
    _reassign_aliases(db, drop_id, keep.id)
    _reassign_industries(db, drop_id, keep.id)
    _reassign_products(db, drop_id, keep.id)
    _reassign_technologies(db, drop_id, keep.id)
    drop.company_status = "merged"
    candidate.status = "accepted"
    candidate.reviewed_by_id = reviewer.id
    candidate.reviewed_at = datetime.now(UTC)
    _reject_other_pending(db, drop_id, candidate.id, reviewer)
    db.flush()
    return keep


def reject_duplicate(db: Session, candidate: DuplicateCandidate, reviewer: User) -> None:
    if candidate.status != "pending":
        raise ValueError("candidate is not pending")
    candidate.status = "rejected"
    candidate.reviewed_by_id = reviewer.id
    candidate.reviewed_at = datetime.now(UTC)
    db.flush()


def _fill_blank_company(keep: Company, drop: Company) -> None:
    if not keep.description and drop.description:
        keep.description = drop.description
    if not keep.website_url and drop.website_url:
        keep.website_url = drop.website_url
    if not keep.primary_domain and drop.primary_domain:
        keep.primary_domain = drop.primary_domain
    if not keep.country_code and drop.country_code:
        keep.country_code = drop.country_code
    if not keep.headquarters_location and drop.headquarters_location:
        keep.headquarters_location = drop.headquarters_location
    if keep.founded_year is None and drop.founded_year is not None:
        keep.founded_year = drop.founded_year
    if not keep.company_status and drop.company_status:
        keep.company_status = drop.company_status


def _reassign_source_records(db: Session, drop_id: UUID, keep_id: UUID) -> None:
    for row in db.scalars(
        select(CompanySourceRecord).where(CompanySourceRecord.company_id == drop_id)
    ).all():
        row.company_id = keep_id


def _reassign_identifiers(db: Session, drop_id: UUID, keep_id: UUID) -> None:
    for row in db.scalars(
        select(CompanyIdentifier).where(CompanyIdentifier.company_id == drop_id)
    ).all():
        clash = db.scalar(
            select(CompanyIdentifier).where(
                CompanyIdentifier.identifier_type == row.identifier_type,
                CompanyIdentifier.identifier_value == row.identifier_value,
                CompanyIdentifier.company_id == keep_id,
            )
        )
        if clash is None:
            row.company_id = keep_id


def _reassign_domains(db: Session, drop_id: UUID, keep_id: UUID) -> None:
    for row in db.scalars(
        select(CompanyDomain).where(CompanyDomain.company_id == drop_id)
    ).all():
        clash = db.scalar(
            select(CompanyDomain).where(
                CompanyDomain.company_id == keep_id,
                CompanyDomain.domain == row.domain,
            )
        )
        if clash is None:
            row.company_id = keep_id


def _reassign_aliases(db: Session, drop_id: UUID, keep_id: UUID) -> None:
    for row in db.scalars(
        select(CompanyAlias).where(CompanyAlias.company_id == drop_id)
    ).all():
        clash = db.scalar(
            select(CompanyAlias).where(
                CompanyAlias.company_id == keep_id,
                CompanyAlias.normalized_alias == row.normalized_alias,
            )
        )
        if clash is None:
            row.company_id = keep_id


def _reassign_industries(db: Session, drop_id: UUID, keep_id: UUID) -> None:
    for row in db.scalars(
        select(CompanyIndustry).where(CompanyIndustry.company_id == drop_id)
    ).all():
        clash = db.scalar(
            select(CompanyIndustry).where(
                CompanyIndustry.company_id == keep_id,
                CompanyIndustry.industry_name == row.industry_name,
                CompanyIndustry.assignment_method == row.assignment_method,
            )
        )
        if clash is None:
            row.company_id = keep_id


def _reassign_products(db: Session, drop_id: UUID, keep_id: UUID) -> None:
    for row in db.scalars(
        select(CompanyProduct).where(CompanyProduct.company_id == drop_id)
    ).all():
        clash = db.scalar(
            select(CompanyProduct).where(
                CompanyProduct.company_id == keep_id,
                CompanyProduct.product_name == row.product_name,
                CompanyProduct.assignment_method == row.assignment_method,
            )
        )
        if clash is None:
            row.company_id = keep_id


def _reassign_technologies(db: Session, drop_id: UUID, keep_id: UUID) -> None:
    for row in db.scalars(
        select(CompanyTechnology).where(CompanyTechnology.company_id == drop_id)
    ).all():
        clash = db.scalar(
            select(CompanyTechnology).where(
                CompanyTechnology.company_id == keep_id,
                CompanyTechnology.technology_name == row.technology_name,
                CompanyTechnology.assignment_method == row.assignment_method,
            )
        )
        if clash is None:
            row.company_id = keep_id


def _reject_other_pending(
    db: Session,
    drop_id: UUID,
    accepted_id: UUID,
    reviewer: User,
) -> None:
    others = db.scalars(
        select(DuplicateCandidate).where(
            DuplicateCandidate.status == "pending",
            DuplicateCandidate.id != accepted_id,
        )
    ).all()
    now = datetime.now(UTC)
    for row in others:
        if drop_id in {row.left_company_id, row.right_company_id}:
            row.status = "rejected"
            row.reviewed_by_id = reviewer.id
            row.reviewed_at = now
