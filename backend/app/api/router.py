from fastapi import APIRouter

from app.api import auth, health
from app.api.admin import applications as admin_applications
from app.api.admin import audit as admin_audit
from app.api.admin import awards as admin_awards
from app.api.admin import divisions as admin_divisions
from app.api.admin import matches as admin_matches
from app.api.admin import players as admin_players
from app.api.admin import seasons as admin_seasons
from app.api.admin import squads as admin_squads
from app.api.admin import teams as admin_teams
from app.api.admin import tournaments as admin_tournaments
from app.api.admin import users as admin_users
from app.api.admin import venues as admin_venues
from app.api.captain import applications as captain_applications
from app.api.captain import matches as captain_matches
from app.api.captain import team as captain_team
from app.api.public import home, matches, players, seasons, stats, teams, tournaments
from app.api.referee import matches as referee_matches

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
# Панель админа (задачи 4.2–4.8): пользователи и аудит, сезоны и окна, дивизионы, площадки,
# команды и аккаунты, игроки и составы, заявки, турниры и матчи, протокол, награды
api_router.include_router(admin_users.router)
api_router.include_router(admin_audit.router)
api_router.include_router(admin_seasons.router)
api_router.include_router(admin_divisions.router)
api_router.include_router(admin_venues.router)
api_router.include_router(admin_teams.router)
api_router.include_router(admin_players.router)
api_router.include_router(admin_squads.router)
api_router.include_router(admin_applications.router)
api_router.include_router(admin_tournaments.router)
api_router.include_router(admin_matches.router)
api_router.include_router(admin_awards.router)
# Панель капитана (задачи 4.9, 4.10, 4.12) и судьи (задача 4.11)
api_router.include_router(captain_team.router)
api_router.include_router(captain_applications.router)
api_router.include_router(captain_matches.router)
api_router.include_router(referee_matches.router)
