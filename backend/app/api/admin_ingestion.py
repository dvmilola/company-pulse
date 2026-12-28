from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.connectors.csv_import.importer import CsvImportError, parse_csv
from app.core.config import settings
from app.core.db import get_db
from app.ingestion.jobs import enqueue_ingestion, retry_ingestion_job
from app.models.data_source import DataSource
from app.models.ingestion_job import IngestionJob
from app.models.ingestion_job_log import IngestionJobLog
from app.models.user import User
from app.schemas.ingestion import (
    IngestionJobCreate,
    IngestionJobLogOut,
    IngestionJobOut,
)

router = APIRouter(prefix="/api/v1/admin/ingestion", tags=["admin"])


@router.post("/jobs", response_model=IngestionJobOut, status_code=status.HTTP_201_CREATED)
def create_job(
    body: IngestionJobCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> IngestionJob:
    source = _enabled_source(db, body.source)
    payload: dict[str, object] = {}
    if source.name == "wikidata":
        payload = {"qids": body.qids, "limit": body.limit, "offset": body.offset}
    elif source.name == "github":
        payload = {"orgs": body.orgs, "limit": body.limit, "page": body.page}
    elif source.name == "companies_house":
        if not settings.companies_house_api_key:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="COMPANIES_HOUSE_API_KEY is not set",
            )
        payload = {
            "company_numbers": body.company_numbers,
            "limit": body.limit,
            "start_index": body.start_index,
            "q": body.q,
        }
    elif source.name == "csv":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="upload a CSV with POST /api/v1/admin/ingestion/csv",
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"source '{source.name}' is not ingestible yet",
        )
    return enqueue_ingestion(db, source, body.job_type, payload, user.id)


@router.post("/csv", response_model=IngestionJobOut, status_code=status.HTTP_201_CREATED)
async def create_csv_job(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> IngestionJob:
    source = _enabled_source(db, "csv")
    content = await file.read()
    try:
        parse_csv(content, filename=file.filename)
    except CsvImportError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    payload: dict[str, object] = {
        "filename": file.filename,
        "csv_text": content.decode("utf-8-sig"),
    }
    return enqueue_ingestion(db, source, "csv_import", payload, user.id)


@router.get("/jobs", response_model=list[IngestionJobOut])
def list_jobs(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> list[IngestionJob]:
    return list(
        db.scalars(select(IngestionJob).order_by(IngestionJob.created_at.desc())).all()
    )


@router.get("/jobs/{job_id}", response_model=IngestionJobOut)
def get_job(
    job_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> IngestionJob:
    job = db.get(IngestionJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="job not found")
    return job


@router.get("/jobs/{job_id}/logs", response_model=list[IngestionJobLogOut])
def get_job_logs(
    job_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> list[IngestionJobLog]:
    job = db.get(IngestionJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="job not found")
    return list(
        db.scalars(
            select(IngestionJobLog)
            .where(IngestionJobLog.job_id == job.id)
            .order_by(IngestionJobLog.created_at)
        ).all()
    )


@router.post("/jobs/{job_id}/retry", response_model=IngestionJobOut)
def retry_job(
    job_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> IngestionJob:
    job = db.get(IngestionJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="job not found")
    try:
        return retry_ingestion_job(db, job)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


def _enabled_source(db: Session, name: str) -> DataSource:
    source = db.scalar(select(DataSource).where(DataSource.name == name))
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown source")
    if not source.enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"source '{name}' is disabled",
        )
    return source
