"""Application settings endpoints (Settings page).

Read: admin / supervisor / auditor. Write and reset: admin only. Every write is
audit-logged with the old and new value so configuration changes are traceable.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.enums import RoleName
from app.models.user import User
from app.schemas.setting import SettingRead, SettingUpdate
from app.services import audit_service, settings_service

router = APIRouter(prefix="/settings", tags=["settings"])


def _current(db: Session, key: str) -> dict | None:
    return next((s for s in settings_service.get_all(db) if s["key"] == key), None)


@router.get("", response_model=list[SettingRead])
def list_settings(
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR, RoleName.AUDITOR)),
) -> list[dict]:
    return settings_service.get_all(db)


@router.put("/{key}", response_model=SettingRead)
def update_setting(
    key: str,
    payload: SettingUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(RoleName.ADMIN)),
) -> dict:
    before = _current(db, key)
    try:
        updated = settings_service.update(db, key, payload.value, actor_user_id=admin.id)
    except settings_service.UnknownSettingError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown setting '{key}'")
    except settings_service.InvalidSettingValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    audit_service.record(
        db,
        action="setting.update",
        actor_user_id=admin.id,
        entity_type="setting",
        metadata={"key": key, "old": before["value"] if before else None, "new": updated["value"]},
    )
    db.commit()
    return updated


@router.delete("/{key}", response_model=SettingRead)
def reset_setting(
    key: str,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(RoleName.ADMIN)),
) -> dict:
    try:
        removed = settings_service.reset(db, key)
    except settings_service.UnknownSettingError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown setting '{key}'")
    if removed:
        audit_service.record(
            db,
            action="setting.reset",
            actor_user_id=admin.id,
            entity_type="setting",
            metadata={"key": key},
        )
    db.commit()
    current = _current(db, key)
    assert current is not None  # key validated above
    return current
