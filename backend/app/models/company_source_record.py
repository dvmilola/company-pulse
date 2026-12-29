import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class CompanySourceRecord(Base):
    __tablename__ = "company_source_records"
    __table_args__ = (
        UniqueConstraint(
            "data_source_id",
            "external_id",
            name="uq_source_records_source_external_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Null until entity resolution links the record to a canonical company.
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("companies.id"), index=True
    )
    data_source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("data_sources.id"), index=True
    )
    external_id: Mapped[str] = mapped_column(String(255))
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    normalized_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    provider_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    payload_hash: Mapped[str] = mapped_column(String(64), index=True)
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ingestion_jobs.id"), index=True
    )
    latest_observation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "company_source_observations.id",
            use_alter=True,
            name="fk_source_records_latest_observation",
        )
    )
