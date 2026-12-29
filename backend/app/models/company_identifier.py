import uuid

from sqlalchemy import ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class CompanyIdentifier(Base):
    __tablename__ = "company_identifiers"
    __table_args__ = (
        Index(
            "uq_company_identifiers_type_value_jurisdiction",
            "identifier_type",
            "identifier_value",
            text("COALESCE(issuing_jurisdiction, '')"),
            unique=True,
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), index=True)
    identifier_type: Mapped[str] = mapped_column(String(64))
    identifier_value: Mapped[str] = mapped_column(String(255))
    issuing_jurisdiction: Mapped[str | None] = mapped_column(String(16))
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("company_source_records.id")
    )
    verified_status: Mapped[str] = mapped_column(String(32), default="unverified")
