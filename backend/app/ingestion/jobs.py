import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.base.http import HttpError
from app.connectors.companies_house.connector import CompaniesHouseConnector
from app.connectors.csv_import.connector import CsvConnector
from app.connectors.csv_import.importer import CsvImportError
from app.connectors.github.connector import GitHubConnector
from app.connectors.wikidata.connector import WikidataConnector
from app.core.config import settings
from app.ingestion.cursors import cursor_int, set_cursor
from app.ingestion.pipeline import ingest_record, log_job
from app.models.background_job import BackgroundJob
from app.models.data_source import DataSource
from app.models.ingestion_job import IngestionJob

MAX_JOB_ATTEMPTS = 3


def enqueue_ingestion(
    db: Session,
    source: DataSource,
    job_type: str,
    payload: dict[str, object],
    created_by_id: UUID | None,
) -> IngestionJob:
    job = IngestionJob(
        source_id=source.id,
        created_by_id=created_by_id,
        job_type=job_type,
        status="queued",
        records_processed=0,
        records_failed=0,
        retry_count=0,
    )
    db.add(job)
    db.flush()
    db.add(
        BackgroundJob(
            job_type="ingestion",
            payload={"ingestion_job_id": str(job.id), **payload},
            status="queued",
            attempts=0,
        )
    )
    db.commit()
    db.refresh(job)
    return job


def run_ingestion_job(db: Session, ingestion_job_id: UUID | str) -> None:
    job_id = UUID(str(ingestion_job_id))
    job = db.get(IngestionJob, job_id)
    if job is None:
        raise RuntimeError(f"ingestion job {ingestion_job_id} not found")

    source = db.get(DataSource, job.source_id)
    if source is None:
        raise RuntimeError("ingestion job source is missing")

    job.status = "running"
    job.started_at = datetime.now(UTC)
    log_job(db, job, f"started {job.job_type} for {source.name}")
    db.commit()

    background = db.scalar(
        select(BackgroundJob).where(
            BackgroundJob.payload["ingestion_job_id"].astext == str(job.id)
        )
    )
    payload = background.payload if background is not None else {}

    try:
        if source.name == "csv":
            _run_csv(db, job, source, payload)
        elif source.name == "wikidata":
            _run_wikidata(db, job, source, payload)
        elif source.name == "github":
            _run_github(db, job, source, payload)
        elif source.name == "companies_house":
            _run_companies_house(db, job, source, payload)
        else:
            raise RuntimeError(f"source '{source.name}' is not ingestible yet")
        job.status = "completed"
        job.completed_at = datetime.now(UTC)
        log_job(
            db,
            job,
            "completed",
            extra={
                "records_processed": job.records_processed,
                "records_failed": job.records_failed,
            },
        )
        if background is not None:
            background.status = "completed"
            background.last_error = None
        db.commit()
    except Exception as exc:
        job.retry_count += 1
        job.error_summary = str(exc)
        log_job(db, job, str(exc), severity="error")
        retryable = _is_retryable(exc) and job.retry_count < MAX_JOB_ATTEMPTS
        if retryable:
            delay = timedelta(seconds=2 ** job.retry_count)
            job.status = "queued"
            job.started_at = None
            job.completed_at = None
            if background is not None:
                background.status = "queued"
                background.last_error = str(exc)
                background.available_at = datetime.now(UTC) + delay
            db.commit()
        else:
            job.status = "failed"
            job.completed_at = datetime.now(UTC)
            if background is not None:
                background.status = "failed"
                background.last_error = str(exc)
            db.commit()
        raise


def _run_csv(
    db: Session, job: IngestionJob, source: DataSource, payload: dict[str, object]
) -> None:
    content = payload.get("csv_text", "")
    if not isinstance(content, str) or not content:
        raise CsvImportError("CSV job is missing file content")
    mapping = payload.get("column_mapping")
    filename = payload.get("filename") or "upload.csv"
    connector, report = CsvConnector.from_bytes(
        content.encode("utf-8"),
        column_mapping=mapping if isinstance(mapping, dict) else None,
        filename=str(filename),
    )
    for error in report.errors:
        job.records_failed += 1
        log_job(
            db,
            job,
            error.message,
            severity="warning",
            extra={"row_number": error.row_number},
        )

    for record in connector._records.values():
        try:
            normalized = connector.normalize(record)
            ingest_record(db, source, record, normalized, job)
            job.records_processed += 1
        except Exception as exc:
            job.records_failed += 1
            log_job(
                db,
                job,
                f"failed to ingest {record.external_id}: {exc}",
                severity="error",
            )
    db.commit()


def _run_wikidata(
    db: Session, job: IngestionJob, source: DataSource, payload: dict[str, object]
) -> None:
    connector = WikidataConnector()
    raw_qids = payload.get("qids") or []
    qids = [str(qid) for qid in raw_qids] if isinstance(raw_qids, list) else []
    discovery_mode = "supplied"
    offset = 0
    if not qids:
        raw_limit = payload.get("limit") or 25
        limit = int(raw_limit) if isinstance(raw_limit, int | str) else 25
        raw_offset = payload.get("offset")
        if raw_offset is None:
            offset = cursor_int(db, "wikidata", "seed_offset")
        else:
            offset = int(raw_offset) if isinstance(raw_offset, int | str) else 0
        qids, discovery_mode = asyncio.run(
            connector.discover_seed_ids(limit=limit, offset=offset)
        )
        log_job(
            db,
            job,
            f"discovered {len(qids)} ids via {discovery_mode} at offset {offset}",
        )
        db.commit()

    records = asyncio.run(connector.fetch_many(qids)) if qids else []
    fetched_ids = {record.external_id for record in records}
    for qid in qids:
        if qid.strip().upper() not in fetched_ids:
            job.records_failed += 1
            log_job(db, job, f"failed to ingest {qid}: not found", severity="error")
            db.commit()

    for record in records:
        try:
            if not connector.looks_like_organisation(record):
                log_job(
                    db,
                    job,
                    f"skipped {record.external_id}: not an organisation",
                    severity="warning",
                )
                db.commit()
                continue
            normalized = connector.normalize(record)
            ingest_record(db, source, record, normalized, job)
            job.records_processed += 1
            db.commit()
        except Exception as exc:
            job.records_failed += 1
            log_job(
                db,
                job,
                f"failed to ingest {record.external_id}: {exc}",
                severity="error",
            )
            db.commit()

    if discovery_mode != "supplied":
        set_cursor(db, "wikidata", "seed_offset", str(offset + len(qids)))
        db.commit()


def _run_github(
    db: Session, job: IngestionJob, source: DataSource, payload: dict[str, object]
) -> None:
    connector = GitHubConnector()
    raw_orgs = payload.get("orgs") or []
    logins = [str(login) for login in raw_orgs] if isinstance(raw_orgs, list) else []
    page = 1
    if not logins:
        raw_limit = payload.get("limit") or 10
        limit = int(raw_limit) if isinstance(raw_limit, int | str) else 10
        raw_page = payload.get("page")
        if raw_page is None:
            page = max(1, cursor_int(db, "github", "org_search_page", default=1))
        else:
            page = int(raw_page) if isinstance(raw_page, int | str) else 1
        logins = asyncio.run(connector.list_org_logins(limit=limit, page=page))
        log_job(db, job, f"discovered {len(logins)} GitHub orgs on page {page}")
        db.commit()

    for login in logins:
        try:
            record = asyncio.run(connector.fetch(login))
            normalized = connector.normalize(record)
            ingest_record(db, source, record, normalized, job)
            job.records_processed += 1
            db.commit()
        except Exception as exc:
            job.records_failed += 1
            log_job(db, job, f"failed to ingest {login}: {exc}", severity="error")
            db.commit()

    if not raw_orgs:
        set_cursor(db, "github", "org_search_page", str(page + 1))
        db.commit()


def _run_companies_house(
    db: Session, job: IngestionJob, source: DataSource, payload: dict[str, object]
) -> None:
    if not settings.companies_house_api_key:
        raise RuntimeError("COMPANIES_HOUSE_API_KEY is not set")

    connector = CompaniesHouseConnector()
    raw_numbers = payload.get("company_numbers") or []
    numbers = [str(item) for item in raw_numbers] if isinstance(raw_numbers, list) else []
    start_index = 0
    if not numbers:
        raw_limit = payload.get("limit") or 20
        limit = int(raw_limit) if isinstance(raw_limit, int | str) else 20
        raw_start = payload.get("start_index")
        if raw_start is None:
            start_index = cursor_int(db, "companies_house", "search_start_index")
        else:
            start_index = int(raw_start) if isinstance(raw_start, int | str) else 0
        query = str(payload.get("q") or "limited")
        numbers = asyncio.run(
            connector.list_company_numbers(limit=limit, start_index=start_index, query=query)
        )
        log_job(
            db,
            job,
            f"discovered {len(numbers)} Companies House numbers at start_index {start_index}",
        )
        db.commit()

    for number in numbers:
        try:
            record = asyncio.run(connector.fetch(number))
            normalized = connector.normalize(record)
            ingest_record(db, source, record, normalized, job)
            job.records_processed += 1
            db.commit()
        except Exception as exc:
            job.records_failed += 1
            log_job(db, job, f"failed to ingest {number}: {exc}", severity="error")
            db.commit()

    if not raw_numbers:
        set_cursor(
            db,
            "companies_house",
            "search_start_index",
            str(start_index + len(numbers)),
        )
        db.commit()


def retry_ingestion_job(db: Session, job: IngestionJob) -> IngestionJob:
    if job.status != "failed":
        raise ValueError("only failed jobs can be retried")
    job.status = "queued"
    job.completed_at = None
    job.started_at = None
    job.error_summary = None
    background = db.scalar(
        select(BackgroundJob).where(
            BackgroundJob.payload["ingestion_job_id"].astext == str(job.id)
        )
    )
    if background is None:
        db.add(
            BackgroundJob(
                job_type="ingestion",
                payload={"ingestion_job_id": str(job.id)},
                status="queued",
                attempts=0,
            )
        )
    else:
        background.status = "queued"
        background.available_at = datetime.now(UTC)
        background.last_error = None
    db.commit()
    db.refresh(job)
    return job


def _is_retryable(exc: Exception) -> bool:
    if isinstance(exc, HttpError):
        if exc.status_code in {429, 500, 502, 503, 504}:
            return True
        if exc.status_code is None:
            return True
    if isinstance(exc, TimeoutError):
        return True
    message = str(exc).lower()
    return "timeout" in message or "temporar" in message or "rate limit" in message
