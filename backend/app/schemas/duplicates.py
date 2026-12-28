from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class DuplicateCandidateOut(BaseModel):
    id: UUID
    left_company_id: UUID
    right_company_id: UUID
    left_name: str
    right_name: str
    reason: str
    evidence: dict[str, Any] | None
    status: str
    created_at: datetime


class DuplicateAcceptIn(BaseModel):
    keep_company_id: UUID
