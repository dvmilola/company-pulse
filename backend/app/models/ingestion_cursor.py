import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class IngestionCursor(Base):
    __tablename__ = "ingestion_cursors"
    __table_args__ = (
        UniqueConstraint(
            "source_name",
            "cursor_key",
            name="uq_ingestion_cursors_source_key",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_name: Mapped[str] = mapped_column(String(64))
    cursor_key: Mapped[str] = mapped_column(String(64))
    cursor_value: Mapped[str] = mapped_column(String(255))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
