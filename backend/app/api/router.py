from fastapi import APIRouter

from app.api import health
from app.api.public import matches, seasons, teams, tournaments

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(seasons.router)
api_router.include_router(tournaments.router)
api_router.include_router(matches.router)
api_router.include_router(teams.router)
