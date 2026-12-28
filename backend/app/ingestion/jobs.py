import asyncio
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.csv_import.connector import CsvConnector
from app.connectors.csv_import.importer import CsvImportError
from app.connectors.wikidata.connector import WikidataConnector
from app.ingestion.pipeline import ingest_record, log_job
from app.models.background_job import BackgroundJob
from app.models.data_source import DataSource
from app.models.ingestion_job import IngestionJob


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
        job.status = "failed"
        job.completed_at = datetime.now(UTC)
        job.error_summary = str(exc)
        log_job(db, job, str(exc), severity="error")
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
    if not qids:
        raw_limit = payload.get("limit") or 10
        limit = int(raw_limit) if isinstance(raw_limit, int | str) else 10
        qids = asyncio.run(connector.list_seed_ids(limit=limit))

    for qid in qids:
        try:
            record = asyncio.run(connector.fetch(str(qid)))
            if not connector.looks_like_organisation(record):
                log_job(db, job, f"skipped {qid}: not an organisation", severity="warning")
                db.commit()
                continue
            normalized = connector.normalize(record)
            ingest_record(db, source, record, normalized, job)
            job.records_processed += 1
            db.commit()
        except Exception as exc:
            job.records_failed += 1
            log_job(db, job, f"failed to ingest {qid}: {exc}", severity="error")
            db.commit()
