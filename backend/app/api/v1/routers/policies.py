"""Policy management + evaluation."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.enums import RoleName
from app.models.policy import Policy
from app.models.user import User
from app.schemas.policy import (
    EvaluateRequest,
    EvaluateResponse,
    PolicyCreate,
    PolicyRead,
    PolicyUpdate,
)
from app.services import audit_service, policy_engine

router = APIRouter(prefix="/policies", tags=["policies"])


@router.get("", response_model=list[PolicyRead])
def list_policies(
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR)),
) -> list[Policy]:
    return list(db.scalars(select(Policy).order_by(Policy.priority, Policy.id)).all())


@router.post("", response_model=PolicyRead, status_code=status.HTTP_201_CREATED)
def create_policy(
    payload: PolicyCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(RoleName.ADMIN)),
) -> Policy:
    policy = Policy(**payload.model_dump())
    db.add(policy)
    db.flush()
    audit_service.record(db, action="policy.create", actor_user_id=admin.id, entity_type="policy", entity_id=policy.id)
    db.commit()
    db.refresh(policy)
    return policy


@router.post("/evaluate", response_model=EvaluateResponse)
def evaluate_policy(
    payload: EvaluateRequest,
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR)),
) -> EvaluateResponse:
    outcome = policy_engine.evaluate_context(db, payload.model_dump())
    return EvaluateResponse(
        response=outcome.response.value,
        matched_policy_id=outcome.policy_id,
        matched_policy_name=outcome.policy_name,
        reason=outcome.reason,
    )


@router.patch("/{policy_id}", response_model=PolicyRead)
def update_policy(
    policy_id: int,
    payload: PolicyUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(RoleName.ADMIN)),
) -> Policy:
    policy = db.get(Policy, policy_id)
    if policy is None:
        raise HTTPException(status_code=404, detail="Policy not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(policy, field, value)
    db.add(policy)
    audit_service.record(db, action="policy.update", actor_user_id=admin.id, entity_type="policy", entity_id=policy.id)
    db.commit()
    db.refresh(policy)
    return policy


@router.delete("/{policy_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_policy(
    policy_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(RoleName.ADMIN)),
):
    from fastapi import Response

    policy = db.get(Policy, policy_id)
    if policy is None:
        raise HTTPException(status_code=404, detail="Policy not found")
    audit_service.record(db, action="policy.delete", actor_user_id=admin.id, entity_type="policy", entity_id=policy.id)
    db.delete(policy)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
