"""User domain service: lookups, authentication, CRUD."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import func, select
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


def delete(db: Session, user: User) -> None:
    db.delete(user)
