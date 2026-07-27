"""Idempotent seeding of baseline roles and the first admin user.

Run via: python -m app.db.seed
Safe to run repeatedly (only creates what is missing).
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.enums import RoleName, ResponseAction
from app.models.role import Role
from app.models.policy import Policy
from app.models.user import User

logger = get_logger("seed")

_ROLE_DESCRIPTIONS = {
    RoleName.ADMIN: "Full administrative access",
    RoleName.SUPERVISOR: "Reviews alerts, incidents and reports",
    RoleName.ACCOUNTANT: "Standard accounting staff",
    RoleName.STAFF: "General staff member",
    RoleName.AUDITOR: "Read-only access to audit logs",
}


def seed_roles(db: Session) -> dict[str, Role]:
    existing = {r.name: r for r in db.scalars(select(Role)).all()}
    for role_name, desc in _ROLE_DESCRIPTIONS.items():
        if role_name.value not in existing:
            role = Role(name=role_name.value, description=desc)
            db.add(role)
            db.flush()
            existing[role.name] = role
            logger.info("Created role: %s", role.name)
    return existing


def seed_admin(db: Session, roles: dict[str, Role]) -> None:
    email = settings.FIRST_ADMIN_EMAIL.lower()
    if db.scalar(select(User).where(User.email == email)):
        logger.info("Admin user already present: %s", email)
        return
    admin = User(
        email=email,
        full_name=settings.FIRST_ADMIN_NAME,
        hashed_password=hash_password(settings.FIRST_ADMIN_PASSWORD),
        role_id=roles[RoleName.ADMIN.value].id,
        is_active=True,
        is_superuser=True,
    )
    db.add(admin)
    logger.info("Created admin user: %s", email)


# Default policy set — reproduces the proposal's decision flow. Priority ascending;
# first active match wins; if nothing matches the engine defaults to LOG.
_DEFAULT_POLICIES = [
    {
        "name": "Block sensitive high-risk activity",
        "description": "Sensitive data handled with high-risk behaviour is blocked.",
        "priority": 10,
        "conditions": {"sensitivity": ["sensitive"], "risk_level": ["high_risk"]},
        "response": ResponseAction.BLOCK,
    },
    {
        "name": "Alert on sensitive exfiltration channels",
        "description": "Suspicious handling of sensitive data via USB/cloud/email raises an alert.",
        "priority": 20,
        "conditions": {
            "sensitivity": ["sensitive"],
            "risk_level": ["suspicious"],
            "destination": ["usb", "cloud", "email"],
        },
        "response": ResponseAction.ALERT,
    },
    {
        "name": "Warn on sensitive suspicious activity",
        "description": "Other suspicious handling of sensitive data warns the user.",
        "priority": 30,
        "conditions": {"sensitivity": ["sensitive"], "risk_level": ["suspicious"]},
        "response": ResponseAction.WARN,
    },
    {
        "name": "Log sensitive normal activity",
        "description": "Normal handling of sensitive data is logged.",
        "priority": 40,
        "conditions": {"sensitivity": ["sensitive"], "risk_level": ["normal"]},
        "response": ResponseAction.LOG,
    },
    {
        "name": "Allow non-sensitive activity",
        "description": "Non-sensitive documents are allowed.",
        "priority": 50,
        "conditions": {"sensitivity": ["non_sensitive"]},
        "response": ResponseAction.ALLOW,
    },
]


def seed_policies(db: Session) -> None:
    existing = {p.name for p in db.scalars(select(Policy)).all()}
    for spec in _DEFAULT_POLICIES:
        if spec["name"] not in existing:
            db.add(Policy(**spec, is_active=True))
            logger.info("Created policy: %s", spec["name"])


def run() -> None:
    configure_logging()
    with SessionLocal() as db:
        roles = seed_roles(db)
        seed_admin(db, roles)
        seed_policies(db)
        db.commit()
    logger.info("Seeding complete.")


if __name__ == "__main__":
    run()
