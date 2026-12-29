import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class GleifGoldenCopyVersion(Base):
    __tablename__ = "gleif_golden_copy_versions"
    __table_args__ = (
        UniqueConstraint("checksum_sha256", name="uq_gleif_golden_copy_checksum"),
        UniqueConstraint("version_label", name="uq_gleif_golden_copy_version_label"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    version_label: Mapped[str] = mapped_column(String(255))
    source_url: Mapped[str | None] = mapped_column(String(1000))
    checksum_sha256: Mapped[str] = mapped_column(String(64))
    downloaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    licence: Mapped[str] = mapped_column(Text, default="CC0")
    byte_size: Mapped[int] = mapped_column(Integer)
    local_path: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
