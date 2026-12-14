from fastapi import APIRouter

from app.api import health
from app.api.public import seasons

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(seasons.router)
