import uuid

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class GleifCopyLeiHash(Base):
    __tablename__ = "gleif_copy_lei_hashes"
    __table_args__ = (
        UniqueConstraint("version_id", "lei", name="uq_gleif_copy_lei_hashes_version_lei"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("gleif_golden_copy_versions.id"), index=True
    )
    lei: Mapped[str] = mapped_column(String(32))
    payload_hash: Mapped[str] = mapped_column(String(64))
