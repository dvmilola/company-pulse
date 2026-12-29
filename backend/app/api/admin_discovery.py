from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.db import get_db
from app.ingestion.bulk_pin import register_bulk_file
from app.ingestion.discovery import (
    DISCOVERABLE_SOURCES,
    ENTITY_CLASSES,
    enqueue_discovery_run,
    enqueue_ingest_batch,
)
from app.ingestion.gleif_pin import register_local_copy
from app.ingestion.quotas import default_targets
from app.ingestion.source_files import SourceFileUnavailable, require_pinned_file
from app.models.bulk_source_file import BulkSourceFile
from app.models.company import Company
from app.models.company_source_record import CompanySourceRecord
from app.models.data_source import DataSource
from app.models.discovery_candidate import DiscoveryCandidate
from app.models.discovery_run import DiscoveryRun
from app.models.gleif_golden_copy import GleifGoldenCopyVersion
from app.models.user import User
from app.schemas.discovery import (
    DiscoveryCandidateOut,
    DiscoveryIngestRequest,
    DiscoveryRunCreate,
    DiscoveryRunOut,
    GleifGoldenCopyCreate,
    GleifGoldenCopyOut,
)

router = APIRouter(prefix="/api/v1/admin/discovery", tags=["admin"])


@router.post("/runs", response_model=DiscoveryRunOut, status_code=status.HTTP_201_CREATED)
def create_run(
    body: DiscoveryRunCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> DiscoveryRun:
    if body.source not in DISCOVERABLE_SOURCES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"source '{body.source}' is not discoverable yet",
        )
    if body.entity_class not in ENTITY_CLASSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="entity_class must be legal_entity, operating_company, or technology_organisation",
        )
    source = db.scalar(select(DataSource).where(DataSource.name == body.source))
    if source is None or not source.enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"source '{body.source}' is disabled",
        )
    if body.source == "companies_house":
        from app.core.config import settings

        if not settings.companies_house_api_key:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="COMPANIES_HOUSE_API_KEY is not set",
            )
    if body.source == "gleif" and body.entity_class != "legal_entity":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GLEIF runs are legal entities only",
        )
    if body.source == "sec_edgar" and body.entity_class != "operating_company":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="SEC EDGAR runs are operating companies only",
        )

    pin_path = None
    pin_checksum = None
    pin_url = None
    pin_version = None
    source_file_id = None
    prior_source_file_id = None
    max_cap = {"gleif": 100000, "sec_edgar": 5000}.get(body.source, 1000)
    page_cap = 500 if body.source in {"gleif", "sec_edgar"} else 50
    max_records = max(1, min(body.max_records, max_cap))
    regional_targets = (
        default_targets(body.regional_targets or None, max_records=max_records)
        if body.source in {"gleif", "sec_edgar"}
        else body.regional_targets
    )
    if body.source == "gleif":
        if body.golden_copy_version_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="GLEIF runs need a registered Golden Copy version",
            )
        gleif_pin = db.get(GleifGoldenCopyVersion, body.golden_copy_version_id)
        if gleif_pin is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Golden Copy version not found",
            )
        try:
            require_pinned_file(Path(gleif_pin.local_path), gleif_pin.checksum_sha256)
        except SourceFileUnavailable as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc
        pin_path = gleif_pin.local_path
        pin_checksum = gleif_pin.checksum_sha256
        pin_url = gleif_pin.source_url
        pin_version = gleif_pin.version_label
        source_file_id = gleif_pin.id
        if body.prior_golden_copy_version_id is not None:
            if body.prior_golden_copy_version_id == gleif_pin.id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="prior Golden Copy version must differ from the run pin",
                )
            prior = db.get(GleifGoldenCopyVersion, body.prior_golden_copy_version_id)
            if prior is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="prior Golden Copy version not found",
                )
            try:
                require_pinned_file(Path(prior.local_path), prior.checksum_sha256)
            except SourceFileUnavailable as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=str(exc),
                ) from exc
            prior_source_file_id = prior.id
    elif body.source == "sec_edgar":
        if body.bulk_file_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="SEC runs need a registered submissions file",
            )
        sec_pin = db.get(BulkSourceFile, body.bulk_file_id)
        if sec_pin is None or sec_pin.source_name != "sec_edgar":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="SEC submissions file not found",
            )
        try:
            require_pinned_file(Path(sec_pin.local_path), sec_pin.checksum_sha256)
        except SourceFileUnavailable as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc
        pin_path = sec_pin.local_path
        pin_checksum = sec_pin.checksum_sha256
        pin_url = sec_pin.source_url
        pin_version = sec_pin.version_label

    run = DiscoveryRun(
        source_name=body.source,
        job_type="discover",
        status="queued",
        scope={
            "country_codes": [code.upper() for code in body.country_codes],
            "country_quotas": body.country_quotas,
            "regional_targets": regional_targets,
            "entity_class": body.entity_class,
            "query": body.query,
            "include_inactive": body.include_inactive,
        },
        cursor_state={
            "page_size": max(1, min(body.page_size, page_cap)),
            "row_number": 0,
        },
        licence_snapshot=source.licence_reference,
        attribution_snapshot=source.attribution_requirements,
        max_records=max_records,
        result_counts={
            "new_canonical": 0,
            "linked_source_records": 0,
            "existing_baseline": _existing_baseline(db),
        },
        created_by_id=user.id,
        pinned_file_path=pin_path,
        pinned_file_checksum=pin_checksum,
        pinned_file_url=pin_url,
        pinned_file_version=pin_version,
        source_file_id=source_file_id,
        prior_source_file_id=prior_source_file_id,
    )
    db.add(run)
    db.flush()
    enqueue_discovery_run(db, run)
    db.refresh(run)
    return run


@router.post(
    "/gleif/versions",
    response_model=GleifGoldenCopyOut,
    status_code=status.HTTP_201_CREATED,
)
def register_gleif_copy(
    body: GleifGoldenCopyCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> GleifGoldenCopyVersion:
    try:
        return register_local_copy(
            db,
            body.local_path,
            source_url=body.source_url,
            version_label=body.version_label,
        )
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except SourceFileUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"cannot read Golden Copy: {exc}",
        ) from exc


@router.post(
    "/sec/versions",
    response_model=GleifGoldenCopyOut,
    status_code=status.HTTP_201_CREATED,
)
def register_sec_copy(
    body: GleifGoldenCopyCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> BulkSourceFile:
    try:
        return register_bulk_file(
            db,
            "sec_edgar",
            body.local_path,
            source_url=body.source_url,
            version_label=body.version_label,
        )
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except SourceFileUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"cannot read SEC submissions file: {exc}",
        ) from exc


@router.get("/sec/versions", response_model=list[GleifGoldenCopyOut])
def list_sec_copies(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> list[BulkSourceFile]:
    return list(
        db.scalars(
            select(BulkSourceFile)
            .where(BulkSourceFile.source_name == "sec_edgar")
            .order_by(BulkSourceFile.downloaded_at.desc())
        ).all()
    )


@router.get("/gleif/versions", response_model=list[GleifGoldenCopyOut])
def list_gleif_copies(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> list[GleifGoldenCopyVersion]:
    return list(
        db.scalars(
            select(GleifGoldenCopyVersion).order_by(
                GleifGoldenCopyVersion.downloaded_at.desc()
            )
        ).all()
    )


@router.get("/runs", response_model=list[DiscoveryRunOut])
def list_runs(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> list[DiscoveryRun]:
    return list(
        db.scalars(select(DiscoveryRun).order_by(DiscoveryRun.created_at.desc())).all()
    )


@router.get("/runs/{run_id}", response_model=DiscoveryRunOut)
def get_run(
    run_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> DiscoveryRun:
    return _run(db, run_id)


@router.post("/runs/{run_id}/pause", response_model=DiscoveryRunOut)
def pause_run(
    run_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> DiscoveryRun:
    run = _run(db, run_id)
    if run.status in {"completed", "failed", "cancelled"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"cannot pause a {run.status} run",
        )
    run.status = "paused"
    db.commit()
    db.refresh(run)
    return run


@router.post("/runs/{run_id}/resume", response_model=DiscoveryRunOut)
def resume_run(
    run_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> DiscoveryRun:
    run = _run(db, run_id)
    if run.status != "paused":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="only paused runs can be resumed",
        )
    run.status = "queued"
    enqueue_discovery_run(db, run)
    db.refresh(run)
    return run


@router.post("/runs/{run_id}/ingest", response_model=DiscoveryRunOut)
def ingest_run(
    run_id: UUID,
    body: DiscoveryIngestRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> DiscoveryRun:
    run = _run(db, run_id)
    if run.status == "paused":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="resume the run before ingesting",
        )
    enqueue_ingest_batch(db, run, body.limit)
    db.refresh(run)
    return run


@router.get("/runs/{run_id}/candidates", response_model=list[DiscoveryCandidateOut])
def list_candidates(
    run_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> list[DiscoveryCandidate]:
    _run(db, run_id)
    return list(
        db.scalars(
            select(DiscoveryCandidate)
            .where(DiscoveryCandidate.run_id == run_id)
            .order_by(DiscoveryCandidate.priority.desc(), DiscoveryCandidate.created_at)
            .limit(200)
        ).all()
    )


def _run(db: Session, run_id: UUID) -> DiscoveryRun:
    run = db.get(DiscoveryRun, run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="run not found")
    return run


def _existing_baseline(db: Session) -> dict[str, int]:
    companies_total = db.scalar(select(func.count()).select_from(Company)) or 0
    legal_entities = db.scalar(
        select(func.count())
        .select_from(Company)
        .where(Company.entity_type == "legal_entity")
    ) or 0
    gleif = db.scalar(select(DataSource).where(DataSource.name == "gleif"))
    gleif_records = 0
    if gleif is not None:
        gleif_records = db.scalar(
            select(func.count())
            .select_from(CompanySourceRecord)
            .where(CompanySourceRecord.data_source_id == gleif.id)
        ) or 0
    return {
        "companies_total": int(companies_total),
        "legal_entities": int(legal_entities),
        "gleif_source_records": int(gleif_records),
    }
