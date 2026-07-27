"""Synthetic user-behaviour event generator.

Builds a roster of synthetic staff and emits activity events describing how they
interact with files across channels (local, email, cloud, USB, printer). Most
events follow each user's normal working pattern; a configurable fraction are
injected anomalies (off-hours bulk transfers of sensitive files to USB/cloud,
mass printing, etc.). Each event carries a ground-truth `is_anomaly` label so the
Isolation Forest model (Phase 6) can be evaluated for detection rate and false
positive rate — even though the model itself trains unsupervised.

Features mirror the proposal's behavioural-analytics inputs: user, role, time,
action, channel, device, file count, file size, sensitivity score and recent
sensitive-file activity.
"""
from __future__ import annotations

import datetime as dt
import random
from dataclasses import dataclass, asdict

from faker import Faker

from data_generation.config import HISTORY_DAYS, REF_DATETIME

fake = Faker()

_WINDOW_START = REF_DATETIME - dt.timedelta(days=HISTORY_DAYS)

ROLES = ["accountant", "staff", "supervisor", "auditor", "admin"]

# Actions and the channels each action can use.
NORMAL_ACTIONS = ["file_access", "print", "email_attachment", "file_copy", "clipboard"]
ANOMALY_ACTIONS = ["file_copy", "cloud_upload", "usb_insert", "email_attachment", "print"]

ACTION_CHANNELS = {
    "file_access": ["local"],
    "clipboard": ["local"],
    "print": ["printer"],
    "email_attachment": ["email"],
    "file_copy": ["usb", "local"],
    "cloud_upload": ["cloud"],
    "usb_insert": ["usb"],
}


@dataclass
class Employee:
    user_id: int
    role: str
    device_id: int


@dataclass
class BehaviourEvent:
    event_id: int
    user_id: int
    role: str
    device_id: int
    timestamp: str
    hour: int
    day_of_week: int
    action: str
    channel: str
    file_count: int
    total_size_bytes: int
    sensitivity_score: float
    recent_sensitive_count: int
    is_anomaly: int


def build_roster(n_users: int) -> list[Employee]:
    roster: list[Employee] = []
    for uid in range(1, n_users + 1):
        # Weight towards accountants/staff, who make up most of a small firm.
        role = random.choices(ROLES, weights=[40, 30, 15, 10, 5], k=1)[0]
        roster.append(Employee(user_id=uid, role=role, device_id=100 + uid))
    return roster


def _work_datetime() -> dt.datetime:
    """A timestamp during normal working hours on a weekday."""
    base = fake.date_time_between(start_date=_WINDOW_START, end_date=REF_DATETIME)
    # Snap onto a weekday, working hours 08:00-17:59.
    while base.weekday() >= 5:  # Sat/Sun
        base -= dt.timedelta(days=1)
    return base.replace(hour=random.randint(8, 17), minute=random.randint(0, 59))


def _offhours_datetime() -> dt.datetime:
    """A timestamp at night or on a weekend."""
    base = fake.date_time_between(start_date=_WINDOW_START, end_date=REF_DATETIME)
    if random.random() < 0.5:
        # Weekend
        while base.weekday() < 5:
            base += dt.timedelta(days=1)
        base = base.replace(hour=random.randint(9, 20))
    else:
        # Late night on any day
        base = base.replace(hour=random.choice([0, 1, 2, 3, 22, 23]))
    return base.replace(minute=random.randint(0, 59))


def make_normal_event(event_id: int, emp: Employee) -> BehaviourEvent:
    ts = _work_datetime()
    action = random.choices(NORMAL_ACTIONS, weights=[45, 20, 20, 10, 5], k=1)[0]
    channel = random.choice(ACTION_CHANNELS[action])
    file_count = random.randint(1, 5)
    avg_size = random.uniform(20_000, 800_000)
    sensitivity = round(random.uniform(0.0, 0.5), 3)
    return BehaviourEvent(
        event_id=event_id,
        user_id=emp.user_id,
        role=emp.role,
        device_id=emp.device_id,
        timestamp=ts.isoformat(timespec="seconds"),
        hour=ts.hour,
        day_of_week=ts.weekday(),
        action=action,
        channel=channel,
        file_count=file_count,
        total_size_bytes=int(avg_size * file_count),
        sensitivity_score=sensitivity,
        recent_sensitive_count=random.randint(0, 3),
        is_anomaly=0,
    )


def make_anomalous_event(event_id: int, emp: Employee) -> BehaviourEvent:
    ts = _offhours_datetime()
    action = random.choices(ANOMALY_ACTIONS, weights=[30, 30, 20, 15, 5], k=1)[0]
    channel = random.choice(ACTION_CHANNELS[action])
    file_count = random.randint(20, 200)
    avg_size = random.uniform(500_000, 6_000_000)
    sensitivity = round(random.uniform(0.75, 1.0), 3)
    return BehaviourEvent(
        event_id=event_id,
        user_id=emp.user_id,
        role=emp.role,
        device_id=emp.device_id,
        timestamp=ts.isoformat(timespec="seconds"),
        hour=ts.hour,
        day_of_week=ts.weekday(),
        action=action,
        channel=channel,
        file_count=file_count,
        total_size_bytes=int(avg_size * file_count),
        sensitivity_score=sensitivity,
        recent_sensitive_count=random.randint(8, 40),
        is_anomaly=1,
    )


def generate_events(
    n_events: int, n_users: int = 25, anomaly_rate: float = 0.05
) -> list[dict]:
    roster = build_roster(n_users)
    events: list[BehaviourEvent] = []
    for i in range(1, n_events + 1):
        emp = random.choice(roster)
        if random.random() < anomaly_rate:
            events.append(make_anomalous_event(i, emp))
        else:
            events.append(make_normal_event(i, emp))
    return [asdict(e) for e in events]
