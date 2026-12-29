from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.gleif.connector import GleifConnector, is_active_entity
from app.ingestion.quotas import QuotaBook, default_targets
from app.ingestion.source_files import require_pinned_file
from app.models.discovery_candidate import DiscoveryCandidate
from app.models.discovery_run import DiscoveryRun

PAGE_SIZE = 200


def stage_gleif_page(db: Session, run: DiscoveryRun) -> None:
    if not run.pinned_file_path or not run.pinned_file_checksum:
        raise RuntimeError("GLEIF run is not pinned to a Golden Copy file")
    path = require_pinned_file(Path(run.pinned_file_path), run.pinned_file_checksum)
    cursor = dict(run.cursor_state or {})
    targets = default_targets(
        run.scope.get("regional_targets") if isinstance(run.scope.get("regional_targets"), dict) else None,
        max_records=run.max_records,
    )
    book = QuotaBook(
        regional_targets=targets,
        max_records=run.max_records,
        actuals=cursor.get("actuals") if isinstance(cursor.get("actuals"), dict) else None,
        extras=cursor.get("extras") if isinstance(cursor.get("extras"), dict) else None,
        quota_skipped=(
            cursor.get("quota_skipped") if isinstance(cursor.get("quota_skipped"), dict) else None
        ),
        phase=str(cursor.get("phase") or "fill"),
        staged=run.staged,
    )
    include_inactive = bool(run.scope.get("include_inactive"))
    raw_page = cursor.get("page_size") or PAGE_SIZE
    page_size = int(raw_page) if isinstance(raw_page, int | str) and str(raw_page).isdigit() else PAGE_SIZE
    connector = GleifConnector()
    bound = connector.bind(path)
    page = bound.iter_rows(cursor, max(1, min(page_size, 500)))
    skip_reasons = dict((run.result_counts or {}).get("skip_reasons") or {})
    staged = 0
    skipped = 0
    eligible = 0
    examined = 0
    version = run.pinned_file_version

    for record in page.records:
        examined += 1
        row = record.payload
        name = str(row.get("Entity.LegalName") or "").strip()
        if not name:
            skipped += 1
            skip_reasons["ineligible"] = int(skip_reasons.get("ineligible") or 0) + 1
            continue
        if not is_active_entity(row, include_inactive):
            skipped += 1
            skip_reasons["ineligible"] = int(skip_reasons.get("ineligible") or 0) + 1
            continue
        eligible += 1
        country = connector.normalize(record).country_code
        existing = db.scalar(
            select(DiscoveryCandidate).where(
                DiscoveryCandidate.source_name == "gleif",
                DiscoveryCandidate.external_id == record.external_id,
            )
        )
        if existing is not None:
            skipped += 1
            skip_reasons["already_present"] = int(skip_reasons.get("already_present") or 0) + 1
            continue
        if not book.allow(country):
            skipped += 1
            book.note_quota_skip(country)
            skip_reasons["quota"] = int(skip_reasons.get("quota") or 0) + 1
            continue
        book.take(country)
        extras = dict(record.extras)
        if version:
            extras["source_version"] = version
        record.extras = extras
        db.add(
            DiscoveryCandidate(
                run_id=run.id,
                source_name="gleif",
                external_id=record.external_id,
                country_code=country,
                priority=10 if country else 1,
                status="discovered",
                raw_hint={"payload": record.payload, "extras": record.extras},
            )
        )
        staged += 1

    run.examined += examined
    run.eligible += eligible
    run.staged += staged
    run.skipped += skipped
    counts = dict(run.result_counts or {})
    counts["skip_reasons"] = skip_reasons
    counts["by_region"] = book.actuals
    counts["quota_targets"] = book.targets
    counts["quota_extras"] = book.extras
    run.result_counts = counts
    next_cursor = dict(page.next_cursor)
    next_cursor.update(book.snapshot())
    run.cursor_state = next_cursor

    if page.exhausted and book.phase == "fill" and book.begin_redistribution():
        run.cursor_state = {
            **book.snapshot(),
            "row_number": 0,
            "last_lei": None,
        }
        run.status = "queued"
        return
    if page.exhausted or run.staged >= run.max_records:
        run.status = "completed"
        run.cursor_state = {**dict(run.cursor_state), "exhausted": True}
        return
    run.status = "queued"
