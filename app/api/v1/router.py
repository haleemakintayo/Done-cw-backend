"""API v1 root router aggregating all domain routers."""

from fastapi import APIRouter

from app.api.v1 import auth, dashboard, goals, partners, reflections, tasks, users

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(dashboard.router)
api_router.include_router(goals.router)
api_router.include_router(tasks.router)
api_router.include_router(partners.router)
api_router.include_router(reflections.router)
