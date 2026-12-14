from fastapi import APIRouter

from app.api import auth, health
from app.api.admin import audit as admin_audit
from app.api.admin import divisions as admin_divisions
from app.api.admin import seasons as admin_seasons
from app.api.admin import users as admin_users
from app.api.admin import venues as admin_venues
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
# Панель админа (задачи 4.2–4.3): пользователи и аудит, сезоны и окна, дивизионы, площадки
api_router.include_router(admin_users.router)
api_router.include_router(admin_audit.router)
api_router.include_router(admin_seasons.router)
api_router.include_router(admin_divisions.router)
api_router.include_router(admin_venues.router)
