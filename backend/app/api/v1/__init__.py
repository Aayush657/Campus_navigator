from fastapi import APIRouter

from app.api.v1 import admin, auth, closures, health, locations, reports, routes, saved_routes

api_router = APIRouter(prefix="/api/v1")
for module in (health, locations, routes, auth, saved_routes, reports, closures, admin):
    api_router.include_router(module.router)
