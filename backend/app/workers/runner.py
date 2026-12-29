import logging
import os
import time
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select

from app.core.db import SessionLocal
from app.ingestion.discovery import run_discovery_job
from app.ingestion.jobs import MAX_JOB_ATTEMPTS, run_ingestion_job
from app.models.background_job import BackgroundJob
from app.models.ingestion_job import IngestionJob

STALE_AFTER = timedelta(minutes=15)

logger = logging.getLogger(__name__)


def recover_stale_jobs() -> int:
    db = SessionLocal()
    recovered = 0
    try:
        cutoff = datetime.now(UTC) - STALE_AFTER
        stale = db.scalars(
            select(BackgroundJob).where(
                BackgroundJob.status == "running",
                BackgroundJob.locked_at.is_not(None),
                BackgroundJob.locked_at < cutoff,
            )
        ).all()
        for job in stale:
            job.status = "queued"
            job.locked_at = None
            job.last_error = "recovered stale running job"
            job.available_at = datetime.now(UTC)
            ingestion_job_id = job.payload.get("ingestion_job_id")
            if isinstance(ingestion_job_id, str):
                ingestion = db.get(IngestionJob, UUID(ingestion_job_id))
                if ingestion is not None and ingestion.status == "running":
                    ingestion.status = "queued"
                    ingestion.started_at = None
                    ingestion.retry_count += 1
                    ingestion.error_summary = "recovered stale running job"
            recovered += 1
        if recovered:
            db.commit()
        else:
            db.rollback()
        return recovered
    finally:
        db.close()


def claim_next_job() -> BackgroundJob | None:
    recover_stale_jobs()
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
        if job.job_type == "discovery":
            run_discovery_job(db, job.payload)
        elif job.job_type == "ingestion":
            ingestion_job_id = job.payload.get("ingestion_job_id")
            if not isinstance(ingestion_job_id, str):
                raise TypeError("ingestion job id missing from background payload")
            run_ingestion_job(db, ingestion_job_id)
        else:
            raise RuntimeError(f"unknown job type {job.job_type}")
        stored = db.get(BackgroundJob, job.id)
        if stored is not None and stored.status == "running":
            stored.status = "completed"
            stored.last_error = None
            db.commit()
    except Exception as exc:
        stored = db.get(BackgroundJob, job.id)
        if stored is not None and stored.status == "running":
            stored.last_error = str(exc)
            if stored.attempts >= MAX_JOB_ATTEMPTS:
                stored.status = "failed"
            else:
                stored.status = "queued"
                stored.available_at = datetime.now(UTC) + timedelta(
                    seconds=2 ** stored.attempts
                )
            db.commit()
        raise
    finally:
        db.close()


def run_forever(poll_seconds: float = 2.0) -> None:
    logger.info("worker pid %s claiming jobs with SKIP LOCKED", os.getpid())
    while True:
        job = claim_next_job()
        if job is None:
            time.sleep(poll_seconds)
            continue
        try:
            process_job(job)
        except Exception:
            logger.exception("background job %s failed", job.id)
