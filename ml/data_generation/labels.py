"""Document class + sensitivity constants (no third-party dependencies).

Kept free of Faker/pandas so inference code (and the backend) can import the
class list and sensitivity mapping without pulling in data-generation deps.
"""
from __future__ import annotations

DOC_CLASSES = [
    "payroll",
    "tax",
    "invoice",
    "financial_statement",
    "bank_statement",
    "client_records",
    "administrative",
    "unknown",
]

SENSITIVE_CLASSES = {
    "payroll",
    "tax",
    "invoice",
    "financial_statement",
    "bank_statement",
    "client_records",
}

SENSITIVITY_MAP = {c: ("sensitive" if c in SENSITIVE_CLASSES else "non_sensitive") for c in DOC_CLASSES}
