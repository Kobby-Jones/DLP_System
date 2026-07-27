"""Dependency to authenticate an enrolled endpoint agent by its token."""
from __future__ import annotations

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.security import AGENT_TOKEN_TYPE, decode_token
from app.db.session import get_db
from app.models.device import Device
from app.models.enums import DeviceStatus

_agent_scheme = HTTPBearer(auto_error=True)

_invalid = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing agent token"
)


def get_current_device(
    creds: HTTPAuthorizationCredentials = Depends(_agent_scheme),
    db: Session = Depends(get_db),
) -> Device:
    try:
        payload = decode_token(creds.credentials)
    except jwt.PyJWTError:
        raise _invalid
    if payload.get("type") != AGENT_TOKEN_TYPE:
        raise _invalid
    device = db.get(Device, int(payload.get("sub", 0)))
    if device is None or device.status == DeviceStatus.REVOKED:
        raise _invalid
    return device
