"""Enumerations shared by ORM models and Pydantic schemas."""
from __future__ import annotations

import enum


class RoleName(str, enum.Enum):
    ADMIN = "admin"
    SUPERVISOR = "supervisor"
    ACCOUNTANT = "accountant"
    STAFF = "staff"
    AUDITOR = "auditor"


class DeviceStatus(str, enum.Enum):
    PENDING = "pending"
    ENROLLED = "enrolled"
    REVOKED = "revoked"


class DocumentClass(str, enum.Enum):
    PAYROLL = "payroll"
    TAX = "tax"
    INVOICE = "invoice"
    FINANCIAL_STATEMENT = "financial_statement"
    BANK_STATEMENT = "bank_statement"
    CLIENT_RECORDS = "client_records"
    ADMINISTRATIVE = "administrative"
    UNKNOWN = "unknown"


class SensitivityLabel(str, enum.Enum):
    SENSITIVE = "sensitive"
    NON_SENSITIVE = "non_sensitive"


class ActionType(str, enum.Enum):
    FILE_ACCESS = "file_access"
    CLIPBOARD = "clipboard"
    USB_INSERT = "usb_insert"
    PRINT = "print"
    FILE_COPY = "file_copy"
    CLOUD_UPLOAD = "cloud_upload"
    EMAIL_ATTACHMENT = "email_attachment"


class RiskLevel(str, enum.Enum):
    NORMAL = "normal"
    SUSPICIOUS = "suspicious"
    HIGH_RISK = "high_risk"


class ResponseAction(str, enum.Enum):
    ALLOW = "allow"
    LOG = "log"
    WARN = "warn"
    ALERT = "alert"
    BLOCK = "block"


class AlertSeverity(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AlertStatus(str, enum.Enum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class IncidentStatus(str, enum.Enum):
    OPEN = "open"
    INVESTIGATING = "investigating"
    CONTAINED = "contained"
    CLOSED = "closed"


class ActorType(str, enum.Enum):
    USER = "user"
    SYSTEM = "system"
    AGENT = "agent"


class ModelType(str, enum.Enum):
    DOCUMENT_CLASSIFIER = "document_classifier"
    BEHAVIOUR_DETECTOR = "behaviour_detector"


class Algorithm(str, enum.Enum):
    SVM = "svm"
    RANDOM_FOREST = "random_forest"
    ISOLATION_FOREST = "isolation_forest"
    TFIDF_SVM = "tfidf_svm"
    TFIDF_RF = "tfidf_rf"
