"""File scanning + classification history."""
from __future__ import annotations

import datetime as dt
import hashlib
import os

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.enums import (
    Algorithm,
    DocumentClass,
    ModelType,
    RoleName,
    SensitivityLabel,
)
from app.models.file import Classification, File
from app.models.model_registry import MLModel
from app.models.user import User
from app.schemas.common import Page
from app.schemas.ml import ScanRequest, ScanResponse
from app.services import audit_service, ml_service

router = APIRouter(tags=["files"])


@router.post("/files/scan", response_model=ScanResponse)
def scan_file(
    payload: ScanRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ScanResponse:
    try:
        result = ml_service.classify_text(payload.text)
    except FileNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Classification model not trained yet.",
        )

    file_hash = hashlib.sha256(payload.text.encode("utf-8")).hexdigest()
    _, ext = os.path.splitext(payload.file_name)
    file = File(
        file_hash=file_hash,
        file_name=payload.file_name,
        file_extension=ext or None,
        size_bytes=payload.size_bytes or len(payload.text.encode("utf-8")),
        source_path=payload.source_path,
        owner_user_id=current_user.id,
        first_seen_at=dt.datetime.now(dt.timezone.utc),
        last_seen_at=dt.datetime.now(dt.timezone.utc),
    )
    db.add(file)
    db.flush()

    active_model = db.scalar(
        select(MLModel).where(
            MLModel.model_type == ModelType.DOCUMENT_CLASSIFIER, MLModel.is_active.is_(True)
        )
    )
    classification = Classification(
        file_id=file.id,
        model_id=active_model.id if active_model else None,
        predicted_class=DocumentClass(result["predicted_class"]),
        sensitivity_label=SensitivityLabel(result["sensitivity_label"]),
        confidence=result["confidence"],
        class_probabilities=result["class_probabilities"],
        classified_at=dt.datetime.now(dt.timezone.utc),
    )
    db.add(classification)
    db.flush()
    audit_service.record(
        db,
        action="file.scan",
        actor_user_id=current_user.id,
        entity_type="file",
        entity_id=file.id,
        metadata={"predicted_class": result["predicted_class"]},
    )
    db.commit()
    return ScanResponse(
        file_id=file.id,
        classification_id=classification.id,
        predicted_class=result["predicted_class"],
        sensitivity_label=result["sensitivity_label"],
        confidence=result["confidence"],
    )


@router.get("/files")
def list_files(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR, RoleName.AUDITOR)),
) -> Page[dict]:
    from sqlalchemy import func

    total = db.scalar(select(func.count()).select_from(File)) or 0
    rows = db.scalars(select(File).order_by(File.id.desc()).limit(limit).offset(offset)).all()
    items = [
        {
            "id": f.id,
            "file_name": f.file_name,
            "file_hash": f.file_hash,
            "size_bytes": f.size_bytes,
            "owner_user_id": f.owner_user_id,
        }
        for f in rows
    ]
    return Page[dict](items=items, total=total, limit=limit, offset=offset)
