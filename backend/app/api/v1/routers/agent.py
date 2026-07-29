"""Endpoint-agent API: enroll, heartbeat, bulk event ingestion."""
from __future__ import annotations

import datetime as dt
import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps_agent import get_current_device
from app.core.config import settings
from app.core.security import create_agent_token
from app.db.session import get_db
from app.models.behaviour import BehaviourEvent
from app.models.device import Device
from app.models.enums import ActorType, DeviceStatus
from app.models.user import User
from app.models.enums import SensitivityLabel
from app.schemas.agent import (
    EnrollRequest,
    EnrollResponse,
    EventDecisionOut,
    EventsAccepted,
    EventsBatch,
    HeartbeatRequest,
)
from app.services import (
    alert_engine,
    audit_service,
    decision_service,
    file_inventory,
    user_service,
)

router = APIRouter(prefix="/agent", tags=["agent"])


@router.post("/enroll", response_model=EnrollResponse)
def enroll(payload: EnrollRequest, db: Session = Depends(get_db)) -> EnrollResponse:
    if not secrets.compare_digest(payload.enrollment_secret, settings.AGENT_ENROLLMENT_SECRET):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid enrollment secret")
    user: User | None = user_service.get_by_email(db, str(payload.user_email).lower())
    if user is None:
        raise HTTPException(status_code=404, detail="user_email does not match a known user")

    device = Device(
        hostname=payload.hostname,
        os=payload.os,
        os_version=payload.os_version,
        agent_version=payload.agent_version,
        mac_address=payload.mac_address,
        assigned_user_id=user.id,
        enrollment_token=secrets.token_hex(16),
        status=DeviceStatus.ENROLLED,
        last_seen_at=dt.datetime.now(dt.timezone.utc),
    )
    db.add(device)
    db.flush()
    audit_service.record(
        db,
        action="agent.enroll",
        actor_type=ActorType.AGENT,
        entity_type="device",
        entity_id=device.id,
        metadata={"hostname": device.hostname, "user_id": user.id},
    )
    db.commit()
    return EnrollResponse(
        device_id=device.id,
        agent_token=create_agent_token(device.id),
        assigned_user_id=user.id,
    )


@router.post("/heartbeat")
def heartbeat(
    payload: HeartbeatRequest,
    db: Session = Depends(get_db),
    device: Device = Depends(get_current_device),
) -> dict:
    device.last_seen_at = dt.datetime.now(dt.timezone.utc)
    if payload.agent_version:
        device.agent_version = payload.agent_version
    db.add(device)
    db.commit()
    return {"status": "ok", "device_id": device.id}


@router.post("/events", response_model=EventsAccepted)
def ingest_events(
    batch: EventsBatch,
    db: Session = Depends(get_db),
    device: Device = Depends(get_current_device),
) -> EventsAccepted:
    now = dt.datetime.now(dt.timezone.utc)
    count = 0
    new_files = 0
    outcomes: list[EventDecisionOut] = []
    for index, ev in enumerate(batch.events):
        features = {"recent_sensitive_count": ev.recent_sensitive_count}
        if ev.file_name:
            features["file_name"] = ev.file_name
        if ev.file_hash:
            features["file_hash"] = ev.file_hash
        behaviour_event = BehaviourEvent(
            user_id=device.assigned_user_id,
            device_id=device.id,
            action=ev.action,
            channel=ev.channel,
            file_count=ev.file_count,
            total_size_bytes=ev.total_size_bytes,
            sensitivity_score=ev.sensitivity_score,
            features=features,
            occurred_at=ev.occurred_at or now,
            received_at=now,
        )
        db.add(behaviour_event)
        db.flush()
        # Record the files behind this event so the server keeps an inventory of
        # what the agents have actually seen (the dashboard's "Files scanned").
        new_files += file_inventory.record_event_files(
            db,
            event_in=ev,
            device_id=device.id,
            user_id=device.assigned_user_id,
            seen_at=behaviour_event.occurred_at or now,
        )
        # Two-stage decision: sensitivity + behaviour risk -> policy -> response.
        decision = decision_service.evaluate_event(db, behaviour_event)
        # Serious responses raise alerts (and roll up into incidents).
        alert_engine.raise_for_decision(db, decision)
        outcomes.append(
            EventDecisionOut(
                index=index,
                action=ev.action.value,
                file_name=ev.file_name,
                response=decision.final_response.value,
                risk_level=decision.risk_level.value,
                sensitivity=(
                    SensitivityLabel.SENSITIVE.value
                    if (ev.sensitivity_score or 0.0) >= decision_service.SENSITIVE_THRESHOLD
                    else SensitivityLabel.NON_SENSITIVE.value
                ),
                reason=decision.reason,
            )
        )
        count += 1
    device.last_seen_at = now
    db.add(device)
    audit_service.record(
        db,
        action="agent.events",
        actor_type=ActorType.AGENT,
        entity_type="device",
        entity_id=device.id,
        metadata={"accepted": count, "new_files": new_files},
    )
    db.commit()
    return EventsAccepted(accepted=count, decisions=outcomes)
