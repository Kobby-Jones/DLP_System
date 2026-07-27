"""Authorization service: time-boxed exemptions for sensitive actions.

The core rule lives here: `find_active` answers "is this user's action covered
by a live grant right now?", and the decision service uses it to downgrade
warn/alert/block to LOG. Authorization changes the response, never the
visibility — the decision is still recorded, tagged with the grant.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.authorization import Authorization

# Guardrail: no open-ended exemptions. A grant may last at most this long;
# recurring needs should be modelled as a policy, not a rolling authorization.
MAX_DURATION = dt.timedelta(days=30)


class AuthorizationError(ValueError):
    pass


def create(
    db: Session,
    *,
    user_id: int,
    granted_by: int,
    reason: str,
    expires_at: dt.datetime,
    starts_at: dt.datetime | None = None,
    device_id: int | None = None,
    action: str | None = None,
    channel: str | None = None,
) -> Authorization:
    """Validate and persist a grant. Caller commits."""
    now = dt.datetime.now(dt.timezone.utc)
    starts_at = _aware(starts_at) if starts_at else now
    expires_at = _aware(expires_at)

    if user_id == granted_by:
        # The two-person rule: the person performing the risky action can never
        # be the person who authorizes it.
        raise AuthorizationError("You cannot authorize your own activity")
    if not reason or not reason.strip():
        raise AuthorizationError("A reason is required")
    if expires_at <= now:
        raise AuthorizationError("expires_at must be in the future")
    if expires_at <= starts_at:
        raise AuthorizationError("expires_at must be after starts_at")
    if expires_at - starts_at > MAX_DURATION:
        raise AuthorizationError(
            f"Authorizations are capped at {MAX_DURATION.days} days; "
            "for a permanent exception, change the policy instead"
        )

    grant = Authorization(
        user_id=user_id,
        device_id=device_id,
        action=action,
        channel=channel,
        granted_by=granted_by,
        reason=reason.strip(),
        starts_at=starts_at,
        expires_at=expires_at,
    )
    db.add(grant)
    db.flush()
    return grant


def revoke(db: Session, grant: Authorization, revoked_by: int) -> Authorization:
    """Mark a grant revoked (idempotent). Caller commits."""
    if grant.revoked_at is None:
        grant.revoked_at = dt.datetime.now(dt.timezone.utc)
        grant.revoked_by = revoked_by
        db.add(grant)
        db.flush()
    return grant


def find_active(
    db: Session,
    *,
    user_id: int | None,
    action: str,
    channel: str,
    device_id: int | None = None,
    at: dt.datetime | None = None,
) -> Authorization | None:
    """Newest live grant covering (user, action, channel[, device]), or None.

    A grant's null action/channel/device matches anything; a set value must
    match exactly. Events without a user can never be authorized.
    """
    if user_id is None:
        return None
    at = at or dt.datetime.now(dt.timezone.utc)
    candidates = db.scalars(
        select(Authorization)
        .where(Authorization.user_id == user_id, Authorization.revoked_at.is_(None))
        .order_by(Authorization.id.desc())
    ).all()
    for grant in candidates:
        if not grant.is_active(at):
            continue
        if grant.action is not None and grant.action != action:
            continue
        if grant.channel is not None and grant.channel != channel:
            continue
        if grant.device_id is not None and device_id is not None and grant.device_id != device_id:
            continue
        return grant
    return None


def _aware(value: dt.datetime) -> dt.datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=dt.timezone.utc)
