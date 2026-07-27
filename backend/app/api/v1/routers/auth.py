"""Authentication routes: login, refresh, logout, me."""
from __future__ import annotations

import datetime as dt

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import (
    REFRESH_TOKEN_TYPE,
    create_access_token,
    create_refresh_token,
    decode_token,
)
from app.db.session import get_db
from app.models.enums import ActorType
from app.models.user import RefreshToken, User
from app.schemas.token import RefreshRequest, TokenPair
from app.schemas.user import UserRead
from app.services import audit_service, user_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _issue_pair(db: Session, user: User) -> TokenPair:
    access = create_access_token(user.id, {"role": user.role.name})
    refresh, jti, expires = create_refresh_token(user.id)
    db.add(
        RefreshToken(
            user_id=user.id,
            jti=jti,
            expires_at=expires,
            revoked=False,
            created_at=dt.datetime.now(dt.timezone.utc),
        )
    )
    return TokenPair(access_token=access, refresh_token=refresh)


@router.post("/login", response_model=TokenPair)
def login(
    request: Request,
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> TokenPair:
    # OAuth2PasswordRequestForm uses `username`; we treat it as the email.
    user = user_service.authenticate(db, form.username, form.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password"
        )
    pair = _issue_pair(db, user)
    user_service.touch_last_login(db, user)
    audit_service.record(
        db,
        action="auth.login",
        actor_user_id=user.id,
        entity_type="user",
        entity_id=user.id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    db.commit()
    return pair


@router.post("/refresh", response_model=TokenPair)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)) -> TokenPair:
    try:
        claims = decode_token(payload.refresh_token)
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    if claims.get("type") != REFRESH_TOKEN_TYPE:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    jti = claims.get("jti")
    stored = db.scalar(select(RefreshToken).where(RefreshToken.jti == jti))
    if stored is None or stored.revoked:
        raise HTTPException(status_code=401, detail="Refresh token revoked or unknown")

    user = user_service.get(db, int(claims["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive")

    # Rotate: revoke old, issue new pair.
    stored.revoked = True
    db.add(stored)
    pair = _issue_pair(db, user)
    db.commit()
    return pair


@router.post("/logout")
def logout(payload: RefreshRequest, db: Session = Depends(get_db)) -> dict:
    try:
        claims = decode_token(payload.refresh_token)
    except jwt.PyJWTError:
        return {"detail": "Logged out"}
    stored = db.scalar(select(RefreshToken).where(RefreshToken.jti == claims.get("jti")))
    if stored is not None and not stored.revoked:
        stored.revoked = True
        db.add(stored)
        audit_service.record(
            db, action="auth.logout", actor_user_id=stored.user_id, actor_type=ActorType.USER
        )
        db.commit()
    return {"detail": "Logged out"}


@router.get("/me", response_model=UserRead)
def me(current_user: User = Depends(get_current_user)) -> User:
    return current_user
