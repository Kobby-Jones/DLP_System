"""Aggregate v1 API router."""
from fastapi import APIRouter

from app.api.v1.routers import (access_windows, agent, alerts, audit, auth, authorizations, decisions, devices, files, health, incidents, models, policies, predict, reports, roles, settings, users)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(roles.router)
api_router.include_router(predict.router)
api_router.include_router(files.router)
api_router.include_router(models.router)
api_router.include_router(agent.router)
api_router.include_router(devices.router)
api_router.include_router(policies.router)
api_router.include_router(decisions.router)
api_router.include_router(alerts.router)
api_router.include_router(incidents.router)
api_router.include_router(audit.router)
api_router.include_router(reports.router)
api_router.include_router(settings.router)
api_router.include_router(authorizations.router)
api_router.include_router(access_windows.router)
