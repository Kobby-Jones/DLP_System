"""Settings service: application configuration editable from the UI.

Settings are a fixed catalogue of known keys, each with a default. The
`settings` table stores only the overrides an admin has saved, and reads merge
defaults with overrides — so a fresh installation shows a fully populated
Settings page without any seeding step, and deleting a row cleanly reverts a
key to its default.

Values are stored in the JSON column as ``{"value": <raw>}`` so scalars
(strings, numbers, booleans) round-trip without a bespoke column per type.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.setting import Setting


@dataclass(frozen=True)
class SettingSpec:
    key: str
    default: Any
    category: str
    description: str
    value_type: str  # "string" | "integer" | "boolean"


# The catalogue of settings the system understands. Unknown keys are rejected,
# which keeps the table from silently accumulating typos.
CATALOGUE: tuple[SettingSpec, ...] = (
    SettingSpec(
        key="organisation.name",
        default="Accounting Firm",
        category="organisation",
        description="Firm name shown on reports and exports.",
        value_type="string",
    ),
    SettingSpec(
        key="organisation.timezone",
        default="Africa/Accra",
        category="organisation",
        description="Timezone used when presenting timestamps in reports.",
        value_type="string",
    ),
    SettingSpec(
        key="alerts.auto_assign_on_ack",
        default=True,
        category="alerts",
        description="Automatically assign an alert to the supervisor who acknowledges it.",
        value_type="boolean",
    ),
    SettingSpec(
        key="alerts.incident_grouping",
        default=True,
        category="alerts",
        description="Group high/critical alerts into one open incident per user.",
        value_type="boolean",
    ),
    SettingSpec(
        key="retention.audit_log_days",
        default=365,
        category="retention",
        description="How long audit-log records are retained before archival (days).",
        value_type="integer",
    ),
    SettingSpec(
        key="retention.behaviour_event_days",
        default=180,
        category="retention",
        description="How long raw behaviour events are retained (days).",
        value_type="integer",
    ),
    SettingSpec(
        key="agent.default_poll_interval_seconds",
        default=3,
        category="agents",
        description="Recommended poll interval for newly deployed endpoint agents (seconds).",
        value_type="integer",
    ),
    SettingSpec(
        key="agent.enforcement_enabled",
        default=True,
        category="agents",
        description="Whether deployed agents should quarantine files on BLOCK decisions "
        "(informational for rollout; each agent reads its own agent.ini).",
        value_type="boolean",
    ),
)

_SPEC_BY_KEY = {s.key: s for s in CATALOGUE}


class UnknownSettingError(KeyError):
    pass


class InvalidSettingValueError(ValueError):
    pass


def _coerce(spec: SettingSpec, value: Any) -> Any:
    """Validate `value` against the spec's declared type."""
    if spec.value_type == "boolean":
        if isinstance(value, bool):
            return value
        raise InvalidSettingValueError(f"'{spec.key}' expects a boolean")
    if spec.value_type == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            raise InvalidSettingValueError(f"'{spec.key}' expects an integer")
        if value < 0:
            raise InvalidSettingValueError(f"'{spec.key}' must be non-negative")
        return value
    # string
    if not isinstance(value, str) or not value.strip():
        raise InvalidSettingValueError(f"'{spec.key}' expects a non-empty string")
    return value.strip()


def _rows_by_key(db: Session) -> dict[str, Setting]:
    return {row.key: row for row in db.scalars(select(Setting)).all()}


def get_all(db: Session) -> list[dict]:
    """Every known setting: its current value (override or default) + metadata."""
    rows = _rows_by_key(db)
    out: list[dict] = []
    for spec in CATALOGUE:
        row = rows.get(spec.key)
        stored = (row.value or {}).get("value") if row is not None else None
        out.append(
            {
                "key": spec.key,
                "value": stored if stored is not None else spec.default,
                "default": spec.default,
                "is_default": stored is None,
                "category": spec.category,
                "description": spec.description,
                "value_type": spec.value_type,
                "updated_at": row.updated_at if row is not None else None,
            }
        )
    return out


def update(db: Session, key: str, value: Any, actor_user_id: int) -> dict:
    """Upsert one setting override. Caller commits. Raises on unknown key/bad value."""
    spec = _SPEC_BY_KEY.get(key)
    if spec is None:
        raise UnknownSettingError(key)
    coerced = _coerce(spec, value)

    row = db.scalar(select(Setting).where(Setting.key == key))
    if row is None:
        row = Setting(key=key, category=spec.category, description=spec.description)
        db.add(row)
    row.value = {"value": coerced}
    row.updated_by = actor_user_id
    row.updated_at = dt.datetime.now(dt.timezone.utc)
    db.flush()
    return {
        "key": spec.key,
        "value": coerced,
        "default": spec.default,
        "is_default": False,
        "category": spec.category,
        "description": spec.description,
        "value_type": spec.value_type,
        "updated_at": row.updated_at,
    }


def reset(db: Session, key: str) -> bool:
    """Remove the override for `key`, reverting it to its default. Caller commits.
    Returns True if an override existed."""
    if key not in _SPEC_BY_KEY:
        raise UnknownSettingError(key)
    row = db.scalar(select(Setting).where(Setting.key == key))
    if row is None:
        return False
    db.delete(row)
    db.flush()
    return True
