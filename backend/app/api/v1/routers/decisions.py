"""Read access to policy decisions (the audit spine)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.behaviour import Decision
from app.models.enums import RoleName
from app.schemas.common import Page
from app.schemas.policy import DecisionRead

router = APIRouter(prefix="/decisions", tags=["decisions"])


@router.get("", response_model=Page[DecisionRead])
def list_decisions(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    response: str | None = Query(None, description="Filter by final response"),
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR, RoleName.AUDITOR)),
) -> Page[DecisionRead]:
    stmt = select(Decision)
    if response:
        stmt = stmt.where(Decision.final_response == response)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Decision.id.desc()).limit(limit).offset(offset)).all()
    return Page[DecisionRead](
        items=[DecisionRead.model_validate(r) for r in rows], total=total, limit=limit, offset=offset
    )


@router.get("/{decision_id}", response_model=DecisionRead)
def get_decision(
    decision_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR, RoleName.AUDITOR)),
) -> Decision:
    decision = db.get(Decision, decision_id)
    if decision is None:
        raise HTTPException(status_code=404, detail="Decision not found")
    return decision
