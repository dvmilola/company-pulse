from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.ingestion.source_files import require_pinned_file, sha256_file
from app.models.gleif_golden_copy import GleifGoldenCopyVersion

GLEIF_LICENCE = "CC0"


def cache_dir() -> Path:
    configured = Path(settings.gleif_cache_dir)
    if configured.is_absolute():
        path = configured
    else:
        path = Path(__file__).resolve().parents[3] / configured
    path.mkdir(parents=True, exist_ok=True)
    return path


def register_local_copy(
    db: Session,
    local_path: str,
    *,
    source_url: str | None = None,
    version_label: str | None = None,
) -> GleifGoldenCopyVersion:
    path = Path(local_path).expanduser().resolve()
    digest = sha256_file(path)
    require_pinned_file(path, digest)
    existing = db.scalar(
        select(GleifGoldenCopyVersion).where(
            GleifGoldenCopyVersion.checksum_sha256 == digest
        )
    )
    if existing is not None:
        existing.local_path = str(path)
        existing.byte_size = path.stat().st_size
        db.commit()
        db.refresh(existing)
        return existing
    label = version_label or path.stem
    clash = db.scalar(
        select(GleifGoldenCopyVersion).where(
            GleifGoldenCopyVersion.version_label == label
        )
    )
    if clash is not None:
        label = f"{label}-{uuid4().hex[:8]}"
    row = GleifGoldenCopyVersion(
        version_label=label,
        source_url=source_url,
        checksum_sha256=digest,
        downloaded_at=datetime.now(UTC),
        licence=GLEIF_LICENCE,
        byte_size=path.stat().st_size,
        local_path=str(path),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def files_required_by_active_runs(db: Session) -> set[Path]:
    from app.ingestion.source_files import ACTIVE_RUN_STATUSES
    from app.models.discovery_run import DiscoveryRun

    rows = db.scalars(
        select(DiscoveryRun).where(DiscoveryRun.status.in_(ACTIVE_RUN_STATUSES))
    ).all()
    paths: set[Path] = set()
    for run in rows:
        if run.pinned_file_path:
            paths.add(Path(run.pinned_file_path))
    return paths
