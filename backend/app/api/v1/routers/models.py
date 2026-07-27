"""Model registry endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.ml import loader
from app.models.enums import RoleName
from app.models.model_registry import MLModel
from app.models.user import User
from app.schemas.ml import ModelRead
from app.services import audit_service, model_registry_service

router = APIRouter(prefix="/models", tags=["models"])


@router.get("", response_model=list[ModelRead])
def list_models(
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR)),
) -> list[MLModel]:
    return list(db.scalars(select(MLModel).order_by(MLModel.model_type, MLModel.id)).all())


@router.get("/{model_id}", response_model=ModelRead)
def get_model(
    model_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR)),
) -> MLModel:
    model = db.get(MLModel, model_id)
    if model is None:
        raise HTTPException(status_code=404, detail="Model not found")
    return model


@router.post("/sync", response_model=list[ModelRead])
def sync_models(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(RoleName.ADMIN)),
) -> list[MLModel]:
    synced = model_registry_service.sync_from_artifacts(db)
    if not synced:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No trained artifacts found to register. Train the models first.",
        )
    audit_service.record(db, action="model.sync", actor_user_id=admin.id, entity_type="model")
    db.commit()
    return synced


@router.post("/{model_id}/activate", response_model=ModelRead)
def activate_model(
    model_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(RoleName.ADMIN)),
) -> MLModel:
    model = db.get(MLModel, model_id)
    if model is None:
        raise HTTPException(status_code=404, detail="Model not found")
    model_registry_service.activate(db, model)
    audit_service.record(
        db, action="model.activate", actor_user_id=admin.id, entity_type="model", entity_id=model.id
    )
    db.commit()
    loader.reset_caches()
    db.refresh(model)
    return model
