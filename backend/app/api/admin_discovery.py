from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.db import get_db
from app.ingestion.discovery import (
    DISCOVERABLE_SOURCES,
    ENTITY_CLASSES,
    enqueue_discovery_run,
    enqueue_ingest_batch,
)
from app.models.data_source import DataSource
from app.models.discovery_candidate import DiscoveryCandidate
from app.models.discovery_run import DiscoveryRun
from app.models.user import User
from app.schemas.discovery import (
    DiscoveryCandidateOut,
    DiscoveryIngestRequest,
    DiscoveryRunCreate,
    DiscoveryRunOut,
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
    run = DiscoveryRun(
        source_name=body.source,
        job_type="discover",
        status="queued",
        scope={
            "country_codes": [code.upper() for code in body.country_codes],
            "country_quotas": body.country_quotas,
            "regional_targets": body.regional_targets,
            "entity_class": body.entity_class,
            "query": body.query,
        },
        cursor_state={"page_size": max(1, min(body.page_size, 50))},
        licence_snapshot=source.licence_reference,
        attribution_snapshot=source.attribution_requirements,
        max_records=max(1, min(body.max_records, 1000)),
        result_counts={"new_canonical": 0, "linked_source_records": 0},
        created_by_id=user.id,
    )
    db.add(run)
    db.flush()
    enqueue_discovery_run(db, run)
    db.refresh(run)
    return run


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
