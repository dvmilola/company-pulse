import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class CompanyDomain(Base):
    __tablename__ = "company_domains"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), index=True)
    domain: Mapped[str] = mapped_column(String(255), index=True)
    # Shared domains are allowed. Subsidiaries can sit on the parent site.
    verification_status: Mapped[str] = mapped_column(String(32), default="unverified")
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("company_source_records.id")
    )
