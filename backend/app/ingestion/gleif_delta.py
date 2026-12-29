from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.connectors.gleif.connector import GleifConnector
from app.ingestion.copy_insert import copy_insert_lei_hashes
from app.ingestion.normalize import payload_hash
from app.ingestion.source_files import require_pinned_file
from app.models.gleif_copy_lei_hash import GleifCopyLeiHash
from app.models.gleif_golden_copy import GleifGoldenCopyVersion

HASH_PAGE = 1000


def ensure_lei_hashes(db: Session, version: GleifGoldenCopyVersion) -> None:
    existing = db.scalar(
        select(func.count())
        .select_from(GleifCopyLeiHash)
        .where(GleifCopyLeiHash.version_id == version.id)
    )
    if existing:
        return
    path = require_pinned_file(Path(version.local_path), version.checksum_sha256)
    connector = GleifConnector()
    bound = connector.bind(path)
    cursor: dict[str, object] = {"row_number": 0}
    pending: list[tuple[str, str]] = []
    while True:
        page = bound.iter_rows(cursor, HASH_PAGE)
        for record in page.records:
            pending.append((record.external_id, payload_hash(record.payload)))
        if pending:
            copy_insert_lei_hashes(db, version.id, pending)
            pending = []
        if page.exhausted:
            break
        cursor = dict(page.next_cursor)


def hashes_for_leis(
    db: Session, version_id: object, leis: list[str]
) -> dict[str, str]:
    if not leis:
        return {}
    rows = db.execute(
        select(GleifCopyLeiHash.lei, GleifCopyLeiHash.payload_hash).where(
            GleifCopyLeiHash.version_id == version_id,
            GleifCopyLeiHash.lei.in_(leis),
        )
    )
    return {str(lei): str(digest) for lei, digest in rows}