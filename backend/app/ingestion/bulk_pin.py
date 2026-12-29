from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingestion.source_files import require_pinned_file, sha256_file
from app.models.bulk_source_file import BulkSourceFile

LICENCE_BY_SOURCE = {
    "sec_edgar": "US government work, public domain",
}


def register_bulk_file(
    db: Session,
    source_name: str,
    local_path: str,
    *,
    source_url: str | None = None,
    version_label: str | None = None,
    licence: str | None = None,
) -> BulkSourceFile:
    path = Path(local_path).expanduser().resolve()
    digest = sha256_file(path)
    require_pinned_file(path, digest)
    existing = db.scalar(
        select(BulkSourceFile).where(
            BulkSourceFile.source_name == source_name,
            BulkSourceFile.checksum_sha256 == digest,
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
        select(BulkSourceFile).where(
            BulkSourceFile.source_name == source_name,
            BulkSourceFile.version_label == label,
        )
    )
    if clash is not None:
        label = f"{label}-{uuid4().hex[:8]}"
    row = BulkSourceFile(
        source_name=source_name,
        version_label=label,
        source_url=source_url,
        checksum_sha256=digest,
        downloaded_at=datetime.now(UTC),
        licence=licence or LICENCE_BY_SOURCE.get(source_name, ""),
        byte_size=path.stat().st_size,
        local_path=str(path),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row
