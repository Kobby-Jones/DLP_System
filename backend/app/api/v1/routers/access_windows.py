"""Access-window endpoints: the administrator decides who may work when.

Read: admin / supervisor / auditor. Create, enable/disable and delete: admin
and supervisor. Every change is audit-logged — a rule that decides whether
someone is blocked is itself evidence.
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.access_window import AccessWindow
from app.models.enums import RoleName
from app.models.user import User
from app.schemas.access_window import (
    AccessCheckResult,
    AccessWindowCreate,
    AccessWindowRead,
    AccessWindowUpdate,
)
from app.services import access_window_service, audit_service, user_service

router = APIRouter(prefix="/access-windows", tags=["access-windows"])


def _to_read(db: Session, window: AccessWindow, now_local: dt.datetime | None = None) -> AccessWindowRead:
    now_local = now_local or dt.datetime.now(access_window_service.org_timezone(db))
    # Built explicitly: `days` is stored as a compact string but exposed as a
    # list, so from_attributes alone would not convert it.
    return AccessWindowRead(
        id=window.id,
        user_id=window.user_id,
        user_email=window.user.email if window.user else None,
        label=window.label,
        days=window.day_list(),
        start_minute=window.start_minute,
        end_minute=window.end_minute,
        outside_response=window.outside_response,
        sensitive_only=window.sensitive_only,
        is_active=window.is_active,
        note=window.note,
        summary=window.describe(),
        currently_inside=window.covers(now_local),
        created_at=window.created_at,
    )


@router.get("", response_model=list[AccessWindowRead])
def list_windows(
    user_id: int | None = None,
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR, RoleName.AUDITOR)),
) -> list[AccessWindowRead]:
    stmt = select(AccessWindow).order_by(AccessWindow.user_id, AccessWindow.id)
    if user_id is not None:
        stmt = stmt.where(AccessWindow.user_id == user_id)
    now_local = dt.datetime.now(access_window_service.org_timezone(db))
    return [_to_read(db, w, now_local) for w in db.scalars(stmt).all()]


@router.post("", response_model=AccessWindowRead, status_code=status.HTTP_201_CREATED)
def create_window(
    payload: AccessWindowCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR)),
) -> AccessWindowRead:
    target = user_service.get(db, payload.user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    try:
        window = access_window_service.create(
            db,
            user_id=payload.user_id,
            label=payload.label,
            days=payload.days,
            start_minute=payload.start_minute,
            end_minute=payload.end_minute,
            outside_response=payload.outside_response,
            sensitive_only=payload.sensitive_only,
            note=payload.note,
            created_by=actor.id,
        )
    except access_window_service.AccessWindowError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    audit_service.record(
        db, action="access_window.create", actor_user_id=actor.id,
        entity_type="access_window", entity_id=window.id,
        metadata={"user_id": payload.user_id, "window": window.describe(),
                  "outside_response": window.outside_response.value},
    )
    db.commit()
    return _to_read(db, window)


@router.patch("/{window_id}", response_model=AccessWindowRead)
def update_window(
    window_id: int,
    payload: AccessWindowUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR)),
) -> AccessWindowRead:
    window = db.get(AccessWindow, window_id)
    if window is None:
        raise HTTPException(status_code=404, detail="Access window not found")
    if payload.is_active is not None:
        access_window_service.set_active(db, window, payload.is_active)
        audit_service.record(
            db, action="access_window.update", actor_user_id=actor.id,
            entity_type="access_window", entity_id=window.id,
            metadata={"is_active": payload.is_active},
        )
    db.commit()
    return _to_read(db, window)


@router.delete("/{window_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_window(
    window_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR)),
):
    window = db.get(AccessWindow, window_id)
    if window is None:
        raise HTTPException(status_code=404, detail="Access window not found")
    audit_service.record(
        db, action="access_window.delete", actor_user_id=actor.id,
        entity_type="access_window", entity_id=window_id,
        metadata={"user_id": window.user_id, "window": window.describe()},
    )
    access_window_service.delete(db, window)
    db.commit()


@router.get("/check/{user_id}", response_model=AccessCheckResult)
def check_user(
    user_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR, RoleName.AUDITOR)),
) -> AccessCheckResult:
    """Is this person permitted to handle sensitive data right now?

    Powers the live "Allowed now / Blocked now" indicator in the dashboard, so
    an administrator can see the effect of a rule before anyone tests it.
    """
    target = user_service.get(db, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    tz = access_window_service.org_timezone(db)
    now_local = dt.datetime.now(tz)
    outcome = access_window_service.evaluate(db, user_id=user_id, is_sensitive=True)
    windows = access_window_service.for_user(db, user_id, active_only=False)
    return AccessCheckResult(
        user_id=user_id,
        allowed_now=not outcome.outside,
        local_time=now_local.strftime("%a %H:%M"),
        timezone=str(tz),
        outside_response=outcome.response,
        reason=outcome.reason,
        windows=[_to_read(db, w, now_local) for w in windows],
    )
