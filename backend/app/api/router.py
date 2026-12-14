from fastapi import APIRouter

from app.api import auth, health
from app.api.public import home, matches, players, seasons, stats, teams, tournaments

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(seasons.router)
api_router.include_router(tournaments.router)
api_router.include_router(matches.router)
api_router.include_router(teams.router)
api_router.include_router(players.router)
api_router.include_router(stats.router)
api_router.include_router(home.router)
