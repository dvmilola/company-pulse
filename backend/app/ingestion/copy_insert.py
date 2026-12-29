import json
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.discovery_candidate import DiscoveryCandidate

_TEMP_CANDIDATES = """
CREATE TEMP TABLE IF NOT EXISTS tmp_discovery_candidates (
    id uuid,
    run_id uuid,
    source_name varchar(64),
    external_id varchar(255),
    country_code varchar(2),
    priority integer,
    status varchar(32),
    payload_hash varchar(64),
    raw_hint jsonb
)
"""

_COPY_SQL = (
    "COPY tmp_discovery_candidates "
    "(id, run_id, source_name, external_id, country_code, priority, status, payload_hash, raw_hint) "
    "FROM STDIN"
)

_INSERT_SQL = """
INSERT INTO discovery_candidates (
    id, run_id, source_name, external_id, country_code, priority, status, payload_hash, raw_hint
)
SELECT id, run_id, source_name, external_id, country_code, priority, status, payload_hash, raw_hint
FROM tmp_discovery_candidates
ON CONFLICT ON CONSTRAINT uq_discovery_candidates_source_external_id DO NOTHING
"""


def copy_insert_candidates(db: Session, rows: list[DiscoveryCandidate]) -> int:
    if not rows:
        return 0
    db.flush()
    db.execute(text(_TEMP_CANDIDATES))
    db.execute(text("TRUNCATE tmp_discovery_candidates"))
    db.flush()
    raw = _dbapi(db)
    with raw.cursor() as cursor, cursor.copy(_COPY_SQL) as copy:
        for row in rows:
            copy.write_row(
                (
                    str(row.id or uuid4()),
                    str(row.run_id) if row.run_id else None,
                    row.source_name,
                    row.external_id,
                    row.country_code,
                    row.priority,
                    row.status,
                    row.payload_hash,
                    json.dumps(row.raw_hint) if row.raw_hint is not None else None,
                )
            )
    result = db.execute(text(_INSERT_SQL))
    return int(result.rowcount or 0)


def copy_insert_lei_hashes(db: Session, version_id: UUID, pairs: list[tuple[str, str]]) -> int:
    if not pairs:
        return 0
    db.flush()
    db.execute(
        text(
            """
            CREATE TEMP TABLE IF NOT EXISTS tmp_gleif_lei_hashes (
                version_id uuid,
                lei varchar(32),
                payload_hash varchar(64)
            )
            """
        )
    )
    db.execute(text("TRUNCATE tmp_gleif_lei_hashes"))
    db.flush()
    raw = _dbapi(db)
    with raw.cursor() as cursor, cursor.copy(
        "COPY tmp_gleif_lei_hashes (version_id, lei, payload_hash) FROM STDIN"
    ) as copy:
        version = str(version_id)
        for lei, digest in pairs:
            copy.write_row((version, lei, digest))
    result = db.execute(
        text(
            """
            INSERT INTO gleif_copy_lei_hashes (id, version_id, lei, payload_hash)
            SELECT gen_random_uuid(), version_id, lei, payload_hash
            FROM tmp_gleif_lei_hashes
            ON CONFLICT ON CONSTRAINT uq_gleif_copy_lei_hashes_version_lei DO NOTHING
            """
        )
    )
    return int(result.rowcount or 0)


def _dbapi(db: Session):
    conn = db.connection()
    raw = conn.connection
    driver = getattr(raw, "driver_connection", None)
    return driver if driver is not None else raw
