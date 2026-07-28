"""User management routes (admin)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.enums import RoleName
from app.models.user import User
from app.schemas.common import Page
from app.schemas.user import UserCreate, UserRead, UserRemovalResult, UserUpdate
from app.services import audit_service, user_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=Page[UserRead])
def list_users(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN)),
) -> Page[UserRead]:
    items, total = user_service.list_users(db, limit=limit, offset=offset)
    return Page[UserRead](
        items=[UserRead.model_validate(u) for u in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(RoleName.ADMIN)),
) -> User:
    if user_service.get_by_email(db, str(payload.email).lower()):
        raise HTTPException(status_code=409, detail="A user with this email already exists")
    try:
        user = user_service.create(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    audit_service.record(
        db,
        action="user.create",
        actor_user_id=admin.id,
        entity_type="user",
        entity_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(user)
    return user


@router.get("/{user_id}", response_model=UserRead)
def get_user(
    user_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN)),
) -> User:
    user = user_service.get(db, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.patch("/{user_id}", response_model=UserRead)
def update_user(
    user_id: int,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(RoleName.ADMIN)),
) -> User:
    user = user_service.get(db, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    try:
        user = user_service.update(db, user, payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    audit_service.record(
        db, action="user.update", actor_user_id=admin.id, entity_type="user", entity_id=user.id
    )
    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}", response_model=UserRemovalResult)
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(RoleName.ADMIN)),
) -> UserRemovalResult:
    """Remove a user.

    Accounts with no history are deleted outright. Accounts referenced by
    devices, events, alerts, audit entries or authorizations are DEACTIVATED
    instead — they can no longer sign in, but the records that name them stay
    intact. Deleting those rows would break the audit trail the system exists
    to provide.
    """
    user = user_service.get(db, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="You cannot delete your own account")

    outcome, linked = user_service.delete_or_deactivate(db, user)
    audit_service.record(
        db,
        action=f"user.{outcome}",
        actor_user_id=admin.id,
        entity_type="user",
        entity_id=user_id,
        metadata={"email": user.email, "linked_records": linked} if linked else
                 {"email": user.email},
    )
    db.commit()
    if outcome == "deleted":
        detail = "Account deleted; it had no monitoring or audit history."
    else:
        summary = ", ".join(f"{count} {name.replace('_', ' ')}"
                            for name, count in sorted(linked.items()))
        detail = (f"Account deactivated and can no longer sign in. It is kept "
                  f"because the audit trail references it ({summary}).")
    return UserRemovalResult(outcome=outcome, detail=detail, linked_records=linked)


@router.post("/{user_id}/reactivate", response_model=UserRead)
def reactivate_user(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(RoleName.ADMIN)),
) -> User:
    """Re-enable a deactivated account."""
    user = user_service.get(db, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    user_service.reactivate(db, user)
    audit_service.record(
        db, action="user.reactivate", actor_user_id=admin.id,
        entity_type="user", entity_id=user.id, metadata={"email": user.email},
    )
    db.commit()
    return user
