from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ingestion_cursor import IngestionCursor


def get_cursor(db: Session, source_name: str, cursor_key: str) -> str | None:
    row = db.scalar(
        select(IngestionCursor).where(
            IngestionCursor.source_name == source_name,
            IngestionCursor.cursor_key == cursor_key,
        )
    )
    return row.cursor_value if row is not None else None


def set_cursor(db: Session, source_name: str, cursor_key: str, cursor_value: str) -> None:
    row = db.scalar(
        select(IngestionCursor).where(
            IngestionCursor.source_name == source_name,
            IngestionCursor.cursor_key == cursor_key,
        )
    )
    if row is None:
        db.add(
            IngestionCursor(
                source_name=source_name,
                cursor_key=cursor_key,
                cursor_value=cursor_value,
            )
        )
        return
    row.cursor_value = cursor_value
    row.updated_at = datetime.now(UTC)


def cursor_int(db: Session, source_name: str, cursor_key: str, default: int = 0) -> int:
    stored = get_cursor(db, source_name, cursor_key)
    if stored is None or not stored.isdigit():
        return default
    return int(stored)
