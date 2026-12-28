import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class CompanyTechnology(Base):
    __tablename__ = "company_technologies"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), index=True)
    technology_name: Mapped[str] = mapped_column(String(255), index=True)
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("company_source_records.id")
    )
    assignment_method: Mapped[str] = mapped_column(String(32))
