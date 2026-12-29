import asyncio
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.base.schemas import RawRecord
from app.connectors.companies_house.connector import CompaniesHouseConnector
from app.connectors.github.connector import GitHubConnector
from app.connectors.gleif.connector import GleifConnector
from app.connectors.sec_edgar.connector import SecEdgarConnector
from app.connectors.wikidata.connector import WikidataConnector
from app.ingestion.gleif_bulk import stage_gleif_page
from app.ingestion.pipeline import ingest_record, log_job
from app.ingestion.resolve import find_existing_company_id
from app.ingestion.sec_bulk import stage_sec_page
from app.ingestion.source_files import SourceFileUnavailable, require_pinned_file
from app.models.background_job import BackgroundJob
from app.models.data_source import DataSource
from app.models.discovery_candidate import DiscoveryCandidate
from app.models.discovery_run import DiscoveryRun
from app.models.ingestion_job import IngestionJob

ENTITY_CLASSES = {
    "legal_entity",
    "operating_company",
    "technology_organisation",
}

DISCOVERABLE_SOURCES = {
    "wikidata": WikidataConnector,
    "github": GitHubConnector,
    "companies_house": CompaniesHouseConnector,
    "gleif": GleifConnector,
    "sec_edgar": SecEdgarConnector,
}

COMMIT_CHUNK = 50
BULK_SOURCES = {"gleif", "sec_edgar"}


def enqueue_discovery_run(db: Session, run: DiscoveryRun) -> BackgroundJob:
    job = BackgroundJob(
        job_type="discovery",
        payload={"discovery_run_id": str(run.id), "action": "discover"},
        status="queued",
        attempts=0,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def enqueue_ingest_batch(db: Session, run: DiscoveryRun, limit: int) -> BackgroundJob:
    job = BackgroundJob(
        job_type="discovery",
        payload={
            "discovery_run_id": str(run.id),
            "action": "ingest_batch",
            "limit": limit,
        },
        status="queued",
        attempts=0,
    )
    db.add(job)
    run.queued_for_ingest += limit
    db.commit()
    db.refresh(job)
    return job


def run_discovery_job(db: Session, payload: dict[str, object]) -> None:
    run_id = payload.get("discovery_run_id")
    if not isinstance(run_id, str):
        raise RuntimeError("discovery run id missing")
    run = db.get(DiscoveryRun, UUID(run_id))
    if run is None:
        raise RuntimeError(f"discovery run {run_id} not found")
    action = str(payload.get("action") or "discover")
    try:
        if action == "ingest_batch":
            limit = payload.get("limit") or 25
            _ingest_batch(db, run, int(limit) if isinstance(limit, int | str) else 25)
            return
        _discover_page(db, run)
    except SourceFileUnavailable as exc:
        run.status = "failed"
        run.error_summary = str(exc)
        db.commit()
        raise


def _require_pinned(run: DiscoveryRun) -> None:
    if not run.pinned_file_path:
        return
    if not run.pinned_file_checksum:
        raise SourceFileUnavailable("pinned source file is missing a checksum")
    require_pinned_file(Path(run.pinned_file_path), run.pinned_file_checksum)


def _discover_page(db: Session, run: DiscoveryRun) -> None:
    if run.status == "paused":
        return
    _require_pinned(run)
    connector_cls = DISCOVERABLE_SOURCES.get(run.source_name)
    if connector_cls is None:
        raise RuntimeError(f"source '{run.source_name}' is not discoverable yet")
    run.status = "running"
    run.updated_at = datetime.now(UTC)
    db.commit()

    remaining = max(0, run.max_records - run.staged)
    if remaining <= 0:
        run.status = "completed"
        db.commit()
        return

    if run.source_name in BULK_SOURCES:
        if run.source_name == "gleif":
            stage_gleif_page(db, run)
        else:
            stage_sec_page(db, run)
        if run.status == "queued":
            db.add(
                BackgroundJob(
                    job_type="discovery",
                    payload={"discovery_run_id": str(run.id), "action": "discover"},
                    status="queued",
                    attempts=0,
                )
            )
        db.commit()
        return

    cursor = dict(run.cursor_state or {})
    cursor["limit"] = min(remaining, int(cursor.get("page_size") or 25))
    page = asyncio.run(connector_cls().discover(run.scope or {}, cursor))
    run.examined += len(page.external_ids)
    staged = 0
    skipped = 0
    for external_id in page.external_ids:
        run.eligible += 1
        existing = db.scalar(
            select(DiscoveryCandidate).where(
                DiscoveryCandidate.source_name == run.source_name,
                DiscoveryCandidate.external_id == external_id,
            )
        )
        if existing is not None:
            skipped += 1
            continue
        if run.staged + staged >= run.max_records:
            skipped += 1
            continue
        db.add(
            DiscoveryCandidate(
                run_id=run.id,
                source_name=run.source_name,
                external_id=external_id,
                status="discovered",
                priority=_priority(run, external_id),
            )
        )
        staged += 1
    run.staged += staged
    run.skipped += skipped
    run.cursor_state = page.next_cursor
    if page.exhausted or run.staged >= run.max_records:
        run.status = "completed"
    else:
        db.add(
            BackgroundJob(
                job_type="discovery",
                payload={"discovery_run_id": str(run.id), "action": "discover"},
                status="queued",
                attempts=0,
            )
        )
        run.status = "queued"
    db.commit()


def _priority(run: DiscoveryRun, external_id: str) -> int:
    score = 1
    if run.source_name == "wikidata" and external_id.startswith("Q"):
        score += 2
    return score


def _ingest_batch(db: Session, run: DiscoveryRun, limit: int) -> None:
    if run.status == "paused":
        return
    _require_pinned(run)
    source = db.scalar(select(DataSource).where(DataSource.name == run.source_name))
    if source is None or not source.enabled:
        raise RuntimeError(f"source '{run.source_name}' is not ingestible")
    candidates = list(
        db.scalars(
            select(DiscoveryCandidate)
            .where(
                DiscoveryCandidate.run_id == run.id,
                DiscoveryCandidate.status == "discovered",
            )
            .order_by(DiscoveryCandidate.priority.desc(), DiscoveryCandidate.created_at)
            .limit(max(1, min(limit, 200 if run.source_name in BULK_SOURCES else 100)))
        ).all()
    )
    if not candidates:
        if run.cursor_state.get("exhausted") or run.status == "completed":
            run.status = "completed"
        db.commit()
        return

    ingestion = IngestionJob(
        source_id=source.id,
        created_by_id=run.created_by_id,
        job_type="discovery_ingest",
        status="running",
        started_at=datetime.now(UTC),
        records_processed=0,
        records_failed=0,
        retry_count=0,
    )
    db.add(ingestion)
    db.flush()
    log_job(db, ingestion, f"ingest batch of {len(candidates)} from run {run.id}")

    connector = DISCOVERABLE_SOURCES[run.source_name]()
    entity_class = run.scope.get("entity_class")
    new_canonical = int((run.result_counts or {}).get("new_canonical") or 0)
    linked = int((run.result_counts or {}).get("linked_source_records") or 0)

    pending = 0
    for candidate in candidates:
        nested = db.begin_nested()
        try:
            existing_id = None
            record = _record_for_candidate(connector, candidate)
            if isinstance(connector, WikidataConnector) and not connector.looks_like_organisation(
                record
            ):
                candidate.status = "skipped"
                candidate.skip_reason = "ineligible"
                run.skipped += 1
                nested.commit()
                pending += 1
                if pending >= COMMIT_CHUNK:
                    db.commit()
                    pending = 0
                continue
            normalized = connector.normalize(record)
            if run.source_name == "gleif":
                normalized.entity_type = "legal_entity"
            elif run.source_name == "sec_edgar":
                normalized.entity_type = "operating_company"
            elif isinstance(entity_class, str) and entity_class in ENTITY_CLASSES:
                normalized.entity_type = entity_class
            existing_id = find_existing_company_id(
                db, source, record.external_id, normalized
            )
            ingest_record(db, source, record, normalized, ingestion)
            candidate.status = "ingested"
            ingestion.records_processed += 1
            run.ingested += 1
            if existing_id is None:
                new_canonical += 1
            else:
                linked += 1
            nested.commit()
            pending += 1
            if pending >= COMMIT_CHUNK:
                db.commit()
                pending = 0
        except Exception as exc:
            nested.rollback()
            candidate.status = "failed"
            candidate.skip_reason = "error"
            ingestion.records_failed += 1
            run.failed += 1
            log_job(
                db,
                ingestion,
                f"failed to ingest {candidate.external_id}: {exc}",
                severity="error",
            )
            db.commit()
            pending = 0

    ingestion.status = "completed"
    ingestion.completed_at = datetime.now(UTC)
    counts = dict(run.result_counts or {})
    counts["new_canonical"] = new_canonical
    counts["linked_source_records"] = linked
    by_country = dict(counts.get("by_country") or {})
    for candidate in candidates:
        if candidate.status == "ingested" and candidate.country_code:
            code = candidate.country_code
            by_country[code] = int(by_country.get(code) or 0) + 1
    counts["by_country"] = by_country
    if run.source_name == "gleif":
        counts["by_entity_type"] = {"legal_entity": run.ingested}
    elif run.source_name == "sec_edgar":
        counts["by_entity_type"] = {"operating_company": run.ingested}
    run.result_counts = counts
    run.updated_at = datetime.now(UTC)
    db.commit()


def _record_for_candidate(connector: object, candidate: DiscoveryCandidate) -> RawRecord:
    hint = candidate.raw_hint or {}
    payload = hint.get("payload") if isinstance(hint, dict) else None
    if isinstance(payload, dict):
        extras = hint.get("extras") if isinstance(hint.get("extras"), dict) else {}
        return RawRecord(
            external_id=candidate.external_id,
            payload=payload,
            extras=extras if isinstance(extras, dict) else {},
        )
    fetch = getattr(connector, "fetch", None)
    if fetch is None:
        raise RuntimeError(f"no payload for {candidate.external_id}")
    return asyncio.run(fetch(candidate.external_id))
