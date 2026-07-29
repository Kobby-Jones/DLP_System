"""Resolve entity IDs into names a person can read.

The API was returning raw foreign keys and the UI had nothing better to show, so
screens ended up rendering "user #2", "device #1" and "Incident #3" — accurate,
useless. This module turns those IDs into the names the records already carry.

Everything here is batched. A page of 100 audit rows referencing 100 entities
resolves in one query per entity type, not 100 queries; the naive per-row lookup
is exactly the kind of thing that makes an audit page crawl once the log grows.

Unresolvable IDs deliberately fall back to "<type> #<id>" rather than being
hidden. An audit trail that silently drops a reference to a deleted device is
worse than one that admits the device is gone.
"""
from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.alert import Alert, Incident
from app.models.authorization import Authorization
from app.models.device import Device
from app.models.file import File
from app.models.model_registry import MLModel
from app.models.policy import Policy
from app.models.user import User

# entity_type (as written into audit_logs) -> (model, attribute holding the name)
_ENTITY_SOURCES: dict[str, tuple[type, str]] = {
    "user": (User, "full_name"),
    "device": (Device, "hostname"),
    "policy": (Policy, "name"),
    "alert": (Alert, "title"),
    "incident": (Incident, "title"),
    "model": (MLModel, "name"),
    "file": (File, "file_name"),
    "authorization": (Authorization, None),  # composed below
}


def _clean_ids(ids: Iterable[int | None]) -> list[int]:
    return sorted({int(i) for i in ids if i is not None})


def user_names(db: Session, user_ids: Iterable[int | None]) -> dict[int, str]:
    """user id -> full name (falling back to email, then to 'User #id')."""
    ids = _clean_ids(user_ids)
    if not ids:
        return {}
    rows = db.scalars(select(User).where(User.id.in_(ids))).all()
    return {
        u.id: (u.full_name or u.email or f"User #{u.id}")
        for u in rows
    }


def device_names(db: Session, device_ids: Iterable[int | None]) -> dict[int, str]:
    """device id -> hostname."""
    ids = _clean_ids(device_ids)
    if not ids:
        return {}
    rows = db.scalars(select(Device).where(Device.id.in_(ids))).all()
    return {d.id: (d.hostname or f"Device #{d.id}") for d in rows}


def incident_titles(db: Session, incident_ids: Iterable[int | None]) -> dict[int, str]:
    """incident id -> title."""
    ids = _clean_ids(incident_ids)
    if not ids:
        return {}
    rows = db.scalars(select(Incident).where(Incident.id.in_(ids))).all()
    return {i.id: (i.title or f"Incident #{i.id}") for i in rows}


def fallback(entity_type: str | None, entity_id: int | None) -> str | None:
    """What to show when an entity can't be resolved (or was deleted)."""
    if not entity_type:
        return None
    if entity_id is None:
        return entity_type.replace("_", " ")
    return f"{entity_type.replace('_', ' ')} #{entity_id}"


def entity_labels(db: Session, pairs: Iterable[tuple[str | None, int | None]]) -> dict:
    """Resolve (entity_type, entity_id) pairs to display labels, batched by type.

    Returns a dict keyed by the original (entity_type, entity_id) tuple.
    """
    wanted: dict[str, set[int]] = {}
    for entity_type, entity_id in pairs:
        if not entity_type or entity_id is None:
            continue
        if entity_type in _ENTITY_SOURCES:
            wanted.setdefault(entity_type, set()).add(int(entity_id))

    resolved: dict[tuple[str, int], str] = {}
    for entity_type, ids in wanted.items():
        model, attribute = _ENTITY_SOURCES[entity_type]
        try:
            rows = db.scalars(select(model).where(model.id.in_(sorted(ids)))).all()
        except Exception:  # noqa: BLE001 - a label lookup must never break a list view
            continue
        for row in rows:
            if entity_type == "authorization":
                label = _authorization_label(db, row)
            else:
                label = getattr(row, attribute, None)
            if label:
                resolved[(entity_type, row.id)] = str(label)

    out: dict = {}
    for entity_type, entity_id in pairs:
        key = (entity_type, entity_id)
        if entity_type and entity_id is not None and (entity_type, int(entity_id)) in resolved:
            out[key] = resolved[(entity_type, int(entity_id))]
        else:
            out[key] = fallback(entity_type, entity_id)
    return out


def _authorization_label(db: Session, grant: Authorization) -> str:
    holder = db.get(User, grant.user_id) if grant.user_id else None
    who = (holder.full_name or holder.email) if holder else f"user #{grant.user_id}"
    scope = grant.action or grant.channel or "all activity"
    return f"{who} — {scope}"
