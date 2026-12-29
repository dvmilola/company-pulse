from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.db import get_db
from app.ingestion.review import accept_duplicate, reject_duplicate
from app.models.company import Company
from app.models.duplicate_candidate import DuplicateCandidate
from app.models.user import User
from app.schemas.duplicates import DuplicateAcceptIn, DuplicateCandidateOut

router = APIRouter(prefix="/api/v1/admin/duplicates", tags=["admin"])


@router.get("", response_model=list[DuplicateCandidateOut])
def list_duplicates(
    status_filter: str = Query(default="pending", alias="status"),
    reason: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> list[DuplicateCandidateOut]:
    stmt = select(DuplicateCandidate).where(DuplicateCandidate.status == status_filter)
    if reason:
        stmt = stmt.where(DuplicateCandidate.reason == reason)
    rows = db.scalars(stmt.order_by(DuplicateCandidate.created_at.desc())).all()
    return [_to_out(db, row) for row in rows]


@router.post("/{candidate_id}/accept", response_model=DuplicateCandidateOut)
def accept_candidate(
    candidate_id: UUID,
    body: DuplicateAcceptIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> DuplicateCandidateOut:
    candidate = _pending(db, candidate_id)
    try:
        accept_duplicate(db, candidate, body.keep_company_id, user)
        db.commit()
        db.refresh(candidate)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return _to_out(db, candidate)


@router.post("/{candidate_id}/reject", response_model=DuplicateCandidateOut)
def reject_candidate(
    candidate_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> DuplicateCandidateOut:
    candidate = _pending(db, candidate_id)
    try:
        reject_duplicate(db, candidate, user)
        db.commit()
        db.refresh(candidate)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return _to_out(db, candidate)


def _pending(db: Session, candidate_id: UUID) -> DuplicateCandidate:
    candidate = db.get(DuplicateCandidate, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="candidate not found")
    if candidate.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="candidate is not pending",
        )
    return candidate


def _to_out(db: Session, row: DuplicateCandidate) -> DuplicateCandidateOut:
    left = db.get(Company, row.left_company_id)
    right = db.get(Company, row.right_company_id)
    return DuplicateCandidateOut(
        id=row.id,
        left_company_id=row.left_company_id,
        right_company_id=row.right_company_id,
        left_name=left.canonical_name if left else "missing",
        right_name=right.canonical_name if right else "missing",
        reason=row.reason,
        evidence=row.evidence,
        status=row.status,
        created_at=row.created_at,
    )
