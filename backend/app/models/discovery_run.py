import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class DiscoveryRun(Base):
    __tablename__ = "discovery_runs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_name: Mapped[str] = mapped_column(String(64), index=True)
    job_type: Mapped[str] = mapped_column(String(32), default="discover")
    status: Mapped[str] = mapped_column(String(32), index=True, default="queued")
    scope: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    cursor_state: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    licence_snapshot: Mapped[str | None] = mapped_column(Text)
    attribution_snapshot: Mapped[str | None] = mapped_column(Text)
    max_records: Mapped[int] = mapped_column(Integer, default=100)
    examined: Mapped[int] = mapped_column(Integer, default=0)
    eligible: Mapped[int] = mapped_column(Integer, default=0)
    staged: Mapped[int] = mapped_column(Integer, default=0)
    queued_for_ingest: Mapped[int] = mapped_column(Integer, default=0)
    ingested: Mapped[int] = mapped_column(Integer, default=0)
    skipped: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    result_counts: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    pinned_file_path: Mapped[str | None] = mapped_column(String(1000))
    pinned_file_checksum: Mapped[str | None] = mapped_column(String(64))
    pinned_file_url: Mapped[str | None] = mapped_column(String(1000))
    pinned_file_version: Mapped[str | None] = mapped_column(String(255))
    source_file_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("gleif_golden_copy_versions.id")
    )
    prior_source_file_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("gleif_golden_copy_versions.id")
    )
    error_summary: Mapped[str | None] = mapped_column(Text)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
