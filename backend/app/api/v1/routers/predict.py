"""Live ML inference endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_current_user
from app.models.user import User
from app.schemas.ml import (
    BehaviourRequest,
    BehaviourResponse,
    ClassifyRequest,
    ClassifyResponse,
)
from app.services import ml_service

router = APIRouter(prefix="/predict", tags=["ml"])

_UNTRAINED = HTTPException(
    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
    detail="Model not trained yet. Run training in the ml/ package first.",
)


@router.post("/classify", response_model=ClassifyResponse)
def classify(payload: ClassifyRequest, _: User = Depends(get_current_user)) -> ClassifyResponse:
    try:
        return ClassifyResponse(**ml_service.classify_text(payload.text))
    except FileNotFoundError:
        raise _UNTRAINED


@router.post("/behaviour", response_model=BehaviourResponse)
def behaviour(payload: BehaviourRequest, _: User = Depends(get_current_user)) -> BehaviourResponse:
    try:
        features = payload.model_dump()
        features["action"] = payload.action.value
        return BehaviourResponse(**ml_service.assess_behaviour(features))
    except FileNotFoundError:
        raise _UNTRAINED
