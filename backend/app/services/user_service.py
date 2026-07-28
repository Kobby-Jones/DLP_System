"""User domain service: lookups, authentication, CRUD."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models.role import Role
from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate


def get(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def get_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email))


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = get_by_email(db, email)
    if not user or not user.is_active:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


def touch_last_login(db: Session, user: User) -> None:
    user.last_login_at = dt.datetime.now(dt.timezone.utc)
    db.add(user)


def list_users(db: Session, limit: int = 50, offset: int = 0) -> tuple[list[User], int]:
    total = db.scalar(select(func.count()).select_from(User)) or 0
    items = list(
        db.scalars(select(User).order_by(User.id).limit(limit).offset(offset)).all()
    )
    return items, total


def create(db: Session, payload: UserCreate) -> User:
    role = db.get(Role, payload.role_id)
    if role is None:
        raise ValueError("role_id does not reference an existing role")
    user = User(
        email=str(payload.email).lower(),
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        role_id=payload.role_id,
        is_active=payload.is_active,
        is_superuser=payload.is_superuser,
    )
    db.add(user)
    db.flush()
    return user


def update(db: Session, user: User, payload: UserUpdate) -> User:
    data = payload.model_dump(exclude_unset=True)
    if "password" in data and data["password"]:
        user.hashed_password = hash_password(data.pop("password"))
    else:
        data.pop("password", None)
    if "role_id" in data and data["role_id"] is not None:
        if db.get(Role, data["role_id"]) is None:
            raise ValueError("role_id does not reference an existing role")
    for field, value in data.items():
        setattr(user, field, value)
    db.add(user)
    db.flush()
    return user


def linked_record_counts(db: Session, user: User) -> dict[str, int]:
    """How many records elsewhere reference this user.

    A user who has ever been seen by the system is referenced by devices,
    behaviour events, decisions, alerts, audit entries or authorizations.
    Those rows ARE the audit trail, so the user row cannot simply be removed —
    see `delete_or_deactivate`.
    """
    from app.models.alert import Alert
    from app.models.audit import AuditLog
    from app.models.authorization import Authorization
    from app.models.behaviour import BehaviourEvent
    from app.models.device import Device

    counts = {
        "devices": db.scalar(
            select(func.count()).select_from(Device).where(Device.assigned_user_id == user.id)
        ) or 0,
        "events": db.scalar(
            select(func.count()).select_from(BehaviourEvent)
            .where(BehaviourEvent.user_id == user.id)
        ) or 0,
        "audit_entries": db.scalar(
            select(func.count()).select_from(AuditLog)
            .where(AuditLog.actor_user_id == user.id)
        ) or 0,
        "authorizations": db.scalar(
            select(func.count()).select_from(Authorization).where(
                or_(Authorization.user_id == user.id,
                    Authorization.granted_by == user.id)
            )
        ) or 0,
        "alerts": db.scalar(
            select(func.count()).select_from(Alert).where(Alert.assigned_to == user.id)
        ) or 0,
    }
    return {k: v for k, v in counts.items() if v}


def delete_or_deactivate(db: Session, user: User) -> tuple[str, dict[str, int]]:
    """Remove a user safely. Caller commits.

    Returns ("deleted", {}) when the account had no history and the row was
    removed outright, or ("deactivated", counts) when it is referenced by
    monitoring or audit records. In the second case the account is disabled
    (cannot sign in, keeps its name on past events) rather than deleted:
    erasing it would either destroy evidence or leave orphaned records, and in
    a compliance tool neither is acceptable.
    """
    linked = linked_record_counts(db, user)
    if linked:
        user.is_active = False
        db.add(user)
        db.flush()
        return "deactivated", linked
    db.delete(user)
    db.flush()
    return "deleted", {}


def reactivate(db: Session, user: User) -> User:
    """Re-enable a previously deactivated account. Caller commits."""
    user.is_active = True
    db.add(user)
    db.flush()
    return user
