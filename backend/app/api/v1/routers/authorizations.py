"""Authorization endpoints: time-boxed exemptions for sensitive actions.

Granting and revoking are supervisor/admin actions; auditors can read. The
service enforces the two-person rule (no self-authorization), a mandatory
expiry, and a 30-day cap. Grants are revoked, never deleted — history stays.
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.authorization import Authorization
from app.models.enums import RoleName
from app.models.user import User
from app.schemas.authorization import AuthorizationCreate, AuthorizationRead
from app.services import audit_service, authorization_service, user_service

router = APIRouter(prefix="/authorizations", tags=["authorizations"])


def _to_read(grant: Authorization) -> AuthorizationRead:
    now = dt.datetime.now(dt.timezone.utc)
    if grant.revoked_at is not None:
        state = "revoked"
    elif grant.is_active(now):
        state = "active"
    elif authorization_service._aware(grant.starts_at) > now:
        state = "scheduled"
    else:
        state = "expired"
    out = AuthorizationRead.model_validate(grant)
    out.status = state
    out.user_email = grant.user.email if grant.user else None
    out.granted_by_email = grant.grantor.email if grant.grantor else None
    return out


@router.get("", response_model=list[AuthorizationRead])
def list_authorizations(
    status_filter: str | None = None,
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR, RoleName.AUDITOR)),
) -> list[AuthorizationRead]:
    grants = db.scalars(select(Authorization).order_by(Authorization.id.desc())).all()
    out = [_to_read(g) for g in grants]
    if status_filter:
        out = [g for g in out if g.status == status_filter]
    return out


@router.post("", response_model=AuthorizationRead, status_code=status.HTTP_201_CREATED)
def create_authorization(
    payload: AuthorizationCreate,
    db: Session = Depends(get_db),
    grantor: User = Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR)),
) -> AuthorizationRead:
    beneficiary = user_service.get_by_email(db, str(payload.user_email).lower())
    if beneficiary is None:
        raise HTTPException(status_code=404, detail="user_email does not match a known user")
    try:
        grant = authorization_service.create(
            db,
            user_id=beneficiary.id,
            granted_by=grantor.id,
            reason=payload.reason,
            expires_at=payload.expires_at,
            starts_at=payload.starts_at,
            device_id=payload.device_id,
            action=payload.action,
            channel=payload.channel,
        )
    except authorization_service.AuthorizationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    audit_service.record(
        db,
        action="authorization.grant",
        actor_user_id=grantor.id,
        entity_type="authorization",
        entity_id=grant.id,
        metadata={
            "user_id": beneficiary.id,
            "action": payload.action,
            "channel": payload.channel,
            "expires_at": grant.expires_at.isoformat(),
            "reason": grant.reason,
        },
    )
    db.commit()
    return _to_read(grant)


@router.post("/{authorization_id}/revoke", response_model=AuthorizationRead)
def revoke_authorization(
    authorization_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR)),
) -> AuthorizationRead:
    grant = db.get(Authorization, authorization_id)
    if grant is None:
        raise HTTPException(status_code=404, detail="Authorization not found")
    already = grant.revoked_at is not None
    authorization_service.revoke(db, grant, revoked_by=actor.id)
    if not already:
        audit_service.record(
            db,
            action="authorization.revoke",
            actor_user_id=actor.id,
            entity_type="authorization",
            entity_id=grant.id,
            metadata={"user_id": grant.user_id},
        )
    db.commit()
    return _to_read(grant)
