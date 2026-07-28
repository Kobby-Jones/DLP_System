"""Turn a behaviour event into a policy decision (the two-stage flow).

For an ingested event: derive document sensitivity, score behavioural risk with
the Isolation Forest (if available), evaluate the policy engine, and persist a
`Decision` linking event -> (classification) -> policy -> response. Resilient: a
missing/failed model degrades risk to 'normal' rather than breaking ingestion.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.behaviour import BehaviourEvent, Decision as DecisionRow
from app.models.enums import ModelType, RiskLevel, SensitivityLabel
from app.models.model_registry import MLModel
from app.services import policy_engine

SENSITIVE_THRESHOLD = 0.5


def _risk_level_for(event: BehaviourEvent, role: str) -> tuple[str, int | None]:
    """Score the event with the behaviour model. Returns (risk_level, model_id)."""
    features = {
        "role": role,
        "action": event.action.value,
        "channel": event.channel or "local",
        "file_count": event.file_count or 1,
        "total_size_bytes": event.total_size_bytes or 0,
        "sensitivity_score": event.sensitivity_score or 0.0,
        "recent_sensitive_count": (event.features or {}).get("recent_sensitive_count", 0),
    }
    occurred = event.occurred_at or dt.datetime.now(dt.timezone.utc)
    features["hour"] = occurred.hour
    features["day_of_week"] = occurred.weekday()

    try:
        from app.ml import loader

        result = loader.get_behaviour_analyzer().assess(features)
        return result.risk_level, None
    except FileNotFoundError:
        return RiskLevel.NORMAL.value, None
    except Exception:  # pragma: no cover - never break ingestion on a model error
        return RiskLevel.NORMAL.value, None


def evaluate_event(db: Session, event: BehaviourEvent) -> DecisionRow:
    """Produce and persist a Decision for a behaviour event. Caller commits."""
    from app.models.user import User

    user = db.get(User, event.user_id) if event.user_id else None
    role = user.role.name if user and user.role else "staff"
    sensitivity = (
        SensitivityLabel.SENSITIVE.value
        if (event.sensitivity_score or 0.0) >= SENSITIVE_THRESHOLD
        else SensitivityLabel.NON_SENSITIVE.value
    )

    # Two-stage flow: behaviour risk is only meaningful for sensitive data, but we
    # always score it so the policy engine can use it; non-sensitive contexts are
    # handled by policies that don't require a risk level.
    risk_level, _ = _risk_level_for(event, role)

    ctx = {
        "sensitivity": sensitivity,
        "risk_level": risk_level,
        "role": role,
        "action": event.action.value,
        "destination": event.channel or "local",
    }
    outcome = policy_engine.evaluate_context(db, ctx)

    # Authorized exception: if a live, matching authorization exists, the
    # serious responses (warn/alert/block) are downgraded to LOG. The action
    # proceeds but stays fully visible — the decision records the grant, and
    # the reason states who authorized it and why. Never downgraded to ALLOW:
    # an authorized sensitive action must still leave a trail.
    from app.models.enums import ResponseAction
    from app.services import access_window_service, authorization_service

    final_response = outcome.response
    reason = outcome.reason
    authorization_id: int | None = None

    # Administrator-defined access windows are checked BEFORE authorizations.
    # They are a direct statement of who may work with sensitive data and when,
    # so they escalate the response immediately — no model inference involved.
    # They only ever escalate: a window never downgrades a stricter policy.
    window = access_window_service.evaluate(
        db,
        user_id=event.user_id,
        is_sensitive=(sensitivity == SensitivityLabel.SENSITIVE.value),
        occurred_at=event.occurred_at,
    )
    if window.outside and window.response is not None:
        if access_window_service.SEVERITY[window.response] > access_window_service.SEVERITY[final_response]:
            final_response = window.response
            reason = f"{window.reason} — response raised to {window.response.value}"
        else:
            reason = f"{reason} ({window.reason})"

    if final_response in (ResponseAction.WARN, ResponseAction.ALERT, ResponseAction.BLOCK):
        grant = authorization_service.find_active(
            db,
            user_id=event.user_id,
            action=event.action.value,
            channel=event.channel or "local",
            device_id=event.device_id,
        )
        if grant is not None:
            final_response = ResponseAction.LOG
            authorization_id = grant.id
            reason = (
                f"{outcome.reason} — downgraded to log by authorization #{grant.id} "
                f"(granted by user #{grant.granted_by}: {grant.reason})"
            )

    active_behaviour_model = db.scalar(
        select(MLModel).where(
            MLModel.model_type == ModelType.BEHAVIOUR_DETECTOR, MLModel.is_active.is_(True)
        )
    )

    decision = DecisionRow(
        behaviour_event_id=event.id,
        classification_id=None,
        behaviour_model_id=active_behaviour_model.id if active_behaviour_model else None,
        matched_policy_id=outcome.policy_id,
        authorization_id=authorization_id,
        risk_level=RiskLevel(risk_level),
        final_response=final_response,
        reason=reason,
        decided_at=dt.datetime.now(dt.timezone.utc),
    )
    db.add(decision)
    db.flush()
    return decision
