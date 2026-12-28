import logging
import time
from datetime import UTC, datetime

from sqlalchemy import select

from app.core.db import SessionLocal
from app.ingestion.jobs import run_ingestion_job
from app.models.background_job import BackgroundJob

logger = logging.getLogger(__name__)


def claim_next_job() -> BackgroundJob | None:
    db = SessionLocal()
    try:
        job = db.scalar(
            select(BackgroundJob)
            .where(
                BackgroundJob.status == "queued",
                BackgroundJob.available_at <= datetime.now(UTC),
            )
            .order_by(BackgroundJob.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if job is None:
            db.rollback()
            return None
        job.status = "running"
        job.locked_at = datetime.now(UTC)
        job.attempts += 1
        db.commit()
        db.refresh(job)
        db.expunge(job)
        return job
    finally:
        db.close()


def process_job(job: BackgroundJob) -> None:
    db = SessionLocal()
    try:
        if job.job_type != "ingestion":
            raise RuntimeError(f"unknown job type {job.job_type}")
        ingestion_job_id = job.payload.get("ingestion_job_id")
        if not isinstance(ingestion_job_id, str):
            raise TypeError("ingestion job id missing from background payload")
        run_ingestion_job(db, ingestion_job_id)
    except Exception as exc:
        stored = db.get(BackgroundJob, job.id)
        if stored is not None:
            stored.last_error = str(exc)
            if stored.attempts >= 3:
                stored.status = "failed"
            else:
                stored.status = "queued"
            db.commit()
        raise
    finally:
        db.close()


def run_forever(poll_seconds: float = 2.0) -> None:
    while True:
        job = claim_next_job()
        if job is None:
            time.sleep(poll_seconds)
            continue
        try:
            process_job(job)
        except Exception:
            logger.exception("background job %s failed", job.id)
