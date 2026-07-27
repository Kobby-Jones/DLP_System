"""Policy engine: map an event context to a response action.

Combines the proposal's decision inputs — document sensitivity, behavioural risk
level, user role, action and destination — against a set of configurable policies
and returns the response: allow / log / warn / alert / block.

A policy's `conditions` is a JSON object of optional matchers, each a list of
allowed values:
    {"sensitivity": ["sensitive"], "risk_level": ["high_risk"],
     "role": [...], "action": [...], "destination": [...]}
An omitted matcher is a wildcard. A policy matches when every matcher it *does*
specify contains the event's value. Active policies are evaluated in ascending
`priority` order and the first match wins; if none match, the safe default is LOG.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import ResponseAction
from app.models.policy import Policy

_MATCH_KEYS = ("sensitivity", "risk_level", "role", "action", "destination")


@dataclass
class Decision:
    response: ResponseAction
    policy_id: int | None
    policy_name: str | None
    reason: str


def matches(conditions: dict, ctx: dict) -> bool:
    """True if every specified condition includes the context's value."""
    for key in _MATCH_KEYS:
        allowed = conditions.get(key)
        if allowed:  # non-empty list => must contain the context value
            if ctx.get(key) not in allowed:
                return False
    return True


def evaluate(policies: list[Policy], ctx: dict) -> Decision:
    """Evaluate priority-ordered policies against a context; first match wins."""
    for policy in policies:
        if policy.is_active and matches(policy.conditions or {}, ctx):
            return Decision(
                response=ResponseAction(policy.response.value if hasattr(policy.response, "value") else policy.response),
                policy_id=policy.id,
                policy_name=policy.name,
                reason=(
                    f"Matched policy '{policy.name}': sensitivity={ctx.get('sensitivity')}, "
                    f"risk={ctx.get('risk_level')}, action={ctx.get('action')}, "
                    f"destination={ctx.get('destination')}"
                ),
            )
    return Decision(
        response=ResponseAction.LOG,
        policy_id=None,
        policy_name=None,
        reason="No policy matched; default action applied.",
    )


def evaluate_context(db: Session, ctx: dict) -> Decision:
    """Load active policies (priority order) and evaluate the context."""
    policies = list(
        db.scalars(
            select(Policy).where(Policy.is_active.is_(True)).order_by(Policy.priority, Policy.id)
        ).all()
    )
    return evaluate(policies, ctx)
