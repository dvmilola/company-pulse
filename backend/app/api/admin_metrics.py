from fastapi import APIRouter, Depends
from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.db import get_db
from app.models.company import Company
from app.models.company_domain import CompanyDomain
from app.models.company_industry import CompanyIndustry
from app.models.company_source_record import CompanySourceRecord
from app.models.data_source import DataSource
from app.models.discovery_run import DiscoveryRun
from app.models.duplicate_candidate import DuplicateCandidate
from app.models.ingestion_job import IngestionJob
from app.models.user import User
from app.schemas.ingestion import IngestionMetricsOut

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


@router.get("/metrics", response_model=IngestionMetricsOut)
def ingestion_metrics(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> IngestionMetricsOut:
    companies_total = db.scalar(select(func.count()).select_from(Company)) or 0
    with_source = db.scalar(
        select(func.count(distinct(CompanySourceRecord.company_id))).where(
            CompanySourceRecord.company_id.is_not(None)
        )
    ) or 0
    with_domain = db.scalar(
        select(func.count()).select_from(Company).where(Company.primary_domain.is_not(None))
    ) or 0
    with_country = db.scalar(
        select(func.count()).select_from(Company).where(Company.country_code.is_not(None))
    ) or 0
    with_description = db.scalar(
        select(func.count()).select_from(Company).where(Company.description.is_not(None))
    ) or 0
    with_industry = db.scalar(
        select(func.count(distinct(CompanyIndustry.company_id)))
    ) or 0
    domain_total = db.scalar(select(func.count()).select_from(CompanyDomain)) or 0
    domain_unverified = db.scalar(
        select(func.count())
        .select_from(CompanyDomain)
        .where(CompanyDomain.verification_status != "verified")
    ) or 0
    pending_duplicates = db.scalar(
        select(func.count())
        .select_from(DuplicateCandidate)
        .where(DuplicateCandidate.status == "pending")
    ) or 0
    jobs_failed = db.scalar(
        select(func.count()).select_from(IngestionJob).where(IngestionJob.status == "failed")
    ) or 0
    jobs_with_retries = db.scalar(
        select(func.count()).select_from(IngestionJob).where(IngestionJob.retry_count > 0)
    ) or 0

    by_source: dict[str, int] = {}
    rows = db.execute(
        select(DataSource.name, func.count(distinct(CompanySourceRecord.company_id)))
        .join(CompanySourceRecord, CompanySourceRecord.data_source_id == DataSource.id)
        .where(CompanySourceRecord.company_id.is_not(None))
        .group_by(DataSource.name)
    ).all()
    for name, count in rows:
        by_source[str(name)] = int(count)

    by_entity_type: dict[str, int] = {}
    for entity_type, count in db.execute(
        select(Company.entity_type, func.count()).group_by(Company.entity_type)
    ).all():
        by_entity_type[str(entity_type)] = int(count)

    by_country: dict[str, int] = {}
    for country, count in db.execute(
        select(Company.country_code, func.count())
        .where(Company.country_code.is_not(None))
        .group_by(Company.country_code)
    ).all():
        by_country[str(country)] = int(count)

    discovery_runs = db.scalar(select(func.count()).select_from(DiscoveryRun)) or 0

    return IngestionMetricsOut(
        companies_total=companies_total,
        companies_by_source=by_source,
        companies_by_entity_type=by_entity_type,
        companies_by_country=by_country,
        percent_with_source_record=_pct(with_source, companies_total),
        percent_with_domain=_pct(with_domain, companies_total),
        percent_with_country=_pct(with_country, companies_total),
        percent_with_industry=_pct(with_industry, companies_total),
        percent_with_description=_pct(with_description, companies_total),
        percent_domains_unverified=_pct(domain_unverified, domain_total),
        pending_duplicates=pending_duplicates,
        jobs_failed=jobs_failed,
        jobs_with_retries=jobs_with_retries,
        discovery_runs=int(discovery_runs),
    )


def _pct(part: int, whole: int) -> float:
    if whole == 0:
        return 0.0
    return round(100.0 * part / whole, 1)
