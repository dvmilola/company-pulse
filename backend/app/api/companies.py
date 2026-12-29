from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.db import get_db
from app.ingestion.normalize import normalize_domain, normalize_name
from app.models.company import Company
from app.models.company_alias import CompanyAlias
from app.models.company_domain import CompanyDomain
from app.models.company_identifier import CompanyIdentifier
from app.models.company_industry import CompanyIndustry
from app.models.company_product import CompanyProduct
from app.models.company_relationship import CompanyRelationship
from app.models.company_source_record import CompanySourceRecord
from app.models.company_technology import CompanyTechnology
from app.models.data_source import DataSource
from app.models.user import User
from app.schemas.company import (
    AliasOut,
    CompanyDetail,
    CompanyListItem,
    CompanyPage,
    DomainOut,
    IdentifierOut,
    IndustryOut,
    ProductOut,
    RelationshipOut,
    SourceRecordOut,
    TechnologyOut,
)

router = APIRouter(prefix="/api/v1/companies", tags=["companies"])

SORT_COLUMNS = {
    "name": Company.canonical_name,
    "updated_at": Company.updated_at,
    "country": Company.country_code,
}


@router.get("", response_model=CompanyPage)
def list_companies(
    q: str | None = None,
    country: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    industry: str | None = None,
    product: str | None = None,
    technology: str | None = None,
    entity_type: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    sort: str = Query(default="name"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> CompanyPage:
    return _search_companies(
        db,
        q,
        country,
        status_filter,
        industry,
        product,
        technology,
        entity_type,
        page,
        page_size,
        sort,
    )


@router.get("/search", response_model=CompanyPage)
def search_companies(
    q: str | None = None,
    country: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    industry: str | None = None,
    product: str | None = None,
    technology: str | None = None,
    entity_type: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    sort: str = Query(default="name"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> CompanyPage:
    return _search_companies(
        db,
        q,
        country,
        status_filter,
        industry,
        product,
        technology,
        entity_type,
        page,
        page_size,
        sort,
    )


@router.get("/{company_id}", response_model=CompanyDetail)
def get_company(
    company_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> CompanyDetail:
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="company not found")

    identifiers = db.scalars(
        select(CompanyIdentifier).where(CompanyIdentifier.company_id == company.id)
    ).all()
    domains = db.scalars(
        select(CompanyDomain).where(CompanyDomain.company_id == company.id)
    ).all()
    industries = db.scalars(
        select(CompanyIndustry).where(CompanyIndustry.company_id == company.id)
    ).all()
    aliases = db.scalars(
        select(CompanyAlias).where(CompanyAlias.company_id == company.id)
    ).all()
    products = db.scalars(
        select(CompanyProduct).where(CompanyProduct.company_id == company.id)
    ).all()
    technologies = db.scalars(
        select(CompanyTechnology).where(CompanyTechnology.company_id == company.id)
    ).all()
    relationships = db.scalars(
        select(CompanyRelationship).where(CompanyRelationship.company_id == company.id)
    ).all()
    detail = CompanyDetail.model_validate(company)
    detail.identifiers = [IdentifierOut.model_validate(row) for row in identifiers]
    detail.domains = [DomainOut.model_validate(row) for row in domains]
    detail.industries = [IndustryOut.model_validate(row) for row in industries]
    detail.aliases = [AliasOut.model_validate(row) for row in aliases]
    detail.products = [ProductOut.model_validate(row) for row in products]
    detail.technologies = [TechnologyOut.model_validate(row) for row in technologies]
    detail.relationships = [RelationshipOut.model_validate(row) for row in relationships]
    return detail


@router.get("/{company_id}/sources", response_model=list[SourceRecordOut])
def get_company_sources(
    company_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[SourceRecordOut]:
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="company not found")

    rows = db.execute(
        select(CompanySourceRecord, DataSource.name)
        .join(DataSource, DataSource.id == CompanySourceRecord.data_source_id)
        .where(CompanySourceRecord.company_id == company.id)
        .order_by(CompanySourceRecord.collected_at.desc())
    ).all()
    return [
        SourceRecordOut(
            id=record.id,
            source_name=source_name,
            external_id=record.external_id,
            collected_at=record.collected_at,
            payload_hash=record.payload_hash,
            normalized_payload=record.normalized_payload,
        )
        for record, source_name in rows
    ]


def _search_companies(
    db: Session,
    q: str | None,
    country: str | None,
    status_filter: str | None,
    industry: str | None,
    product: str | None,
    technology: str | None,
    entity_type: str | None,
    page: int,
    page_size: int,
    sort: str,
) -> CompanyPage:
    stmt = select(Company)
    if q:
        domain = normalize_domain(q)
        name = normalize_name(q) or q.lower()
        alias_ids = select(CompanyAlias.company_id).where(
            or_(
                CompanyAlias.alias.ilike(f"%{q}%"),
                CompanyAlias.normalized_alias.ilike(f"%{name}%"),
            )
        )
        clause = or_(
            Company.canonical_name.ilike(f"%{q}%"),
            Company.normalized_name.ilike(f"%{name}%"),
            Company.id.in_(alias_ids),
        )
        if domain:
            clause = or_(clause, Company.primary_domain == domain)
        stmt = stmt.where(clause)
    if country:
        stmt = stmt.where(Company.country_code == country.upper())
    if status_filter:
        stmt = stmt.where(Company.company_status == status_filter)
    else:
        stmt = stmt.where(
            or_(Company.company_status.is_(None), Company.company_status != "merged")
        )
    if industry:
        industry_ids = select(CompanyIndustry.company_id).where(
            CompanyIndustry.industry_name.ilike(f"%{industry}%")
        )
        stmt = stmt.where(Company.id.in_(industry_ids))
    if product:
        product_ids = select(CompanyProduct.company_id).where(
            CompanyProduct.product_name.ilike(f"%{product}%")
        )
        stmt = stmt.where(Company.id.in_(product_ids))
    if technology:
        technology_ids = select(CompanyTechnology.company_id).where(
            CompanyTechnology.technology_name.ilike(f"%{technology}%")
        )
        stmt = stmt.where(Company.id.in_(technology_ids))
    if entity_type:
        stmt = stmt.where(Company.entity_type == entity_type)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    sort_column = SORT_COLUMNS.get(sort, Company.canonical_name)
    rows = db.scalars(
        stmt.order_by(sort_column).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return CompanyPage(
        items=[CompanyListItem.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )
