import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class CompanyFieldFact(Base):
    __tablename__ = "company_field_facts"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "field_name",
            "observation_id",
            name="uq_company_field_facts_company_field_observation",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), index=True)
    field_name: Mapped[str] = mapped_column(String(64))
    value: Mapped[str] = mapped_column(String(2000))
    observation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("company_source_observations.id"), index=True
    )
    conflict_status: Mapped[str] = mapped_column(String(32))
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
