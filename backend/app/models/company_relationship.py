import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class CompanyRelationship(Base):
    __tablename__ = "company_relationships"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "relationship_type",
            "related_lei",
            "observation_id",
            name="uq_company_relationships_obs",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), index=True)
    related_company_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("companies.id"))
    related_lei: Mapped[str] = mapped_column(String(32), index=True)
    relationship_type: Mapped[str] = mapped_column(String(64))
    observation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("company_source_observations.id")
    )
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
