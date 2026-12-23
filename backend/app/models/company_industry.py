import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class CompanyIndustry(Base):
    __tablename__ = "company_industries"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), index=True)
    taxonomy: Mapped[str] = mapped_column(String(64))
    industry_code: Mapped[str | None] = mapped_column(String(64))
    industry_name: Mapped[str] = mapped_column(String(255))
    assignment_method: Mapped[str] = mapped_column(String(32))
    confidence: Mapped[float | None] = mapped_column(Float)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
