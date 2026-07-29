"""Enrolled devices: the workstations running the DLP agent.

The `devices` table has existed since the initial schema — every agent
enrollment writes to it — but nothing ever exposed it, so there was no way to
see which machines were actually covered. This is that view: who is enrolled,
when they joined, whose machine it is, and whether the agent is still checking
in.

"Online" is derived from `last_seen_at` rather than stored, because a device
that stops sending heartbeats never gets the chance to mark itself offline. Any
agent quiet for more than a few heartbeat intervals is treated as offline, which
is the signal that actually matters: a workstation whose agent has been killed
is a workstation with no DLP coverage.
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.api.filters import DateRange, date_range
from app.db.session import get_db
from app.models.behaviour import BehaviourEvent
from app.models.device import Device
from app.models.enums import DeviceStatus, RoleName
from app.models.user import User
from app.schemas.common import Page
from app.schemas.device import DeviceRead, DeviceUpdate
from app.services import audit_service, labels

router = APIRouter(prefix="/devices", tags=["devices"])

_VIEW = (RoleName.ADMIN, RoleName.SUPERVISOR, RoleName.AUDITOR)
_MANAGE = (RoleName.ADMIN,)

# The agent heartbeats every 30s by default. Three missed beats plus slack is a
# fair line between "briefly offline" and "not reporting".
OFFLINE_AFTER = dt.timedelta(minutes=3)


def _relative(moment: dt.datetime | None, now: dt.datetime) -> str:
    if moment is None:
        return "never"
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.timezone.utc)
    seconds = (now - moment).total_seconds()
    if seconds < 0:
        return "just now"
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        minutes = int(seconds // 60)
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    if seconds < 86400:
        hours = int(seconds // 3600)
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    days = int(seconds // 86400)
    return f"{days} day{'s' if days != 1 else ''} ago"


def _to_read(
    device: Device,
    *,
    user_names: dict[int, str],
    user_emails: dict[int, str],
    event_counts: dict[int, int],
    now: dt.datetime,
) -> DeviceRead:
    last_seen = device.last_seen_at
    if last_seen is not None and last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=dt.timezone.utc)
    return DeviceRead(
        id=device.id,
        hostname=device.hostname,
        os=device.os,
        os_version=device.os_version,
        agent_version=device.agent_version,
        mac_address=device.mac_address,
        status=device.status.value if hasattr(device.status, "value") else device.status,
        assigned_user_id=device.assigned_user_id,
        assigned_user_name=user_names.get(device.assigned_user_id or -1),
        assigned_user_email=user_emails.get(device.assigned_user_id or -1),
        enrolled_at=device.created_at,
        last_seen_at=last_seen,
        is_online=(
            device.status == DeviceStatus.ENROLLED
            and last_seen is not None
            and (now - last_seen) <= OFFLINE_AFTER
        ),
        last_seen_label=_relative(last_seen, now),
        events_reported=event_counts.get(device.id, 0),
    )


@router.get("", response_model=Page[DeviceRead])
def list_devices(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    status: DeviceStatus | None = Query(None, description="Filter by enrollment status"),
    search: str | None = Query(None, description="Match hostname (case-insensitive)"),
    range_: DateRange = Depends(date_range),
    db: Session = Depends(get_db),
    _=Depends(require_roles(*_VIEW)),
) -> Page[DeviceRead]:
    """Devices with the agent installed. The date filter is on enrollment time."""
    stmt = select(Device)
    if status is not None:
        stmt = stmt.where(Device.status == status)
    if search:
        stmt = stmt.where(Device.hostname.ilike(f"%{search.strip()}%"))
    stmt = range_.apply(stmt, Device.created_at)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(Device.created_at.desc(), Device.id.desc()).limit(limit).offset(offset)
    ).all()

    now = dt.datetime.now(dt.timezone.utc)
    user_ids = [d.assigned_user_id for d in rows]
    names = labels.user_names(db, user_ids)
    emails = {
        u.id: u.email
        for u in db.scalars(
            select(User).where(User.id.in_([i for i in user_ids if i is not None] or [-1]))
        ).all()
    }
    counts = {
        device_id: int(count)
        for device_id, count in db.execute(
            select(BehaviourEvent.device_id, func.count())
            .where(BehaviourEvent.device_id.in_([d.id for d in rows] or [-1]))
            .group_by(BehaviourEvent.device_id)
        ).all()
    }

    return Page[DeviceRead](
        items=[
            _to_read(d, user_names=names, user_emails=emails, event_counts=counts, now=now)
            for d in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{device_id}", response_model=DeviceRead)
def get_device(
    device_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_roles(*_VIEW)),
) -> DeviceRead:
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    now = dt.datetime.now(dt.timezone.utc)
    names = labels.user_names(db, [device.assigned_user_id])
    emails = {}
    if device.assigned_user_id:
        user = db.get(User, device.assigned_user_id)
        if user:
            emails[user.id] = user.email
    count = db.scalar(
        select(func.count()).select_from(BehaviourEvent).where(
            BehaviourEvent.device_id == device.id
        )
    ) or 0
    return _to_read(
        device, user_names=names, user_emails=emails,
        event_counts={device.id: int(count)}, now=now,
    )


@router.patch("/{device_id}", response_model=DeviceRead)
def update_device(
    device_id: int,
    payload: DeviceUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*_MANAGE)),
) -> DeviceRead:
    """Revoke or reinstate a device, or reassign it to a different user.

    Revoking is deliberately not a delete: the device's events, decisions and
    audit history stay intact and attributable. A revoked device's agent token
    stops being accepted at the next request.
    """
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")

    data = payload.model_dump(exclude_unset=True)
    if "status" in data and data["status"] is not None:
        try:
            device.status = DeviceStatus(data["status"])
        except ValueError:
            raise HTTPException(status_code=422, detail="Unknown device status")
    if "assigned_user_id" in data:
        new_owner = data["assigned_user_id"]
        if new_owner is not None and db.get(User, new_owner) is None:
            raise HTTPException(status_code=404, detail="Assigned user does not exist")
        device.assigned_user_id = new_owner

    db.add(device)
    audit_service.record(
        db,
        action="device.update",
        actor_user_id=actor.id,
        entity_type="device",
        entity_id=device.id,
        metadata={"status": device.status.value},
    )
    db.commit()
    db.refresh(device)

    now = dt.datetime.now(dt.timezone.utc)
    return _to_read(
        device,
        user_names=labels.user_names(db, [device.assigned_user_id]),
        user_emails={},
        event_counts={},
        now=now,
    )
