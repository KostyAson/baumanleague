"""SQLAlchemy-модели. Все модели импортируются здесь, чтобы Alembic видел их в Base.metadata."""

from app.core.db import Base
from app.models.application import ApplicationDocument, SquadApplication
from app.models.archive_stat import ArchivePlayerStat
from app.models.award import AwardType, PlayerAward
from app.models.match import Match, MatchEvent, MatchLineup, MatchReferee, MatchShootout
from app.models.player import Player
from app.models.season import Season, TransferWindow
from app.models.squad import SquadMembership
from app.models.team import Team
from app.models.tournament import Division, Tournament, TournamentTeam
from app.models.user import AuditLog, User
from app.models.venue import Venue

__all__ = [
    "ApplicationDocument",
    "ArchivePlayerStat",
    "AuditLog",
    "AwardType",
    "Base",
    "Division",
    "Match",
    "MatchEvent",
    "MatchLineup",
    "MatchReferee",
    "MatchShootout",
    "Player",
    "PlayerAward",
    "Season",
    "SquadApplication",
    "SquadMembership",
    "Team",
    "Tournament",
    "TournamentTeam",
    "TransferWindow",
    "User",
    "Venue",
]
