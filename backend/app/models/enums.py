"""Перечисления предметной области (ТЗ, раздел 9). В БД хранятся строками со значением из `.value`."""

from enum import StrEnum


class SeasonHalf(StrEnum):
    SPRING = "spring"
    AUTUMN = "autumn"


class TournamentType(StrEnum):
    LEAGUE = "league"
    CUP = "cup"
    SUPERCUP = "supercup"


class TournamentStatus(StrEnum):
    PLANNED = "planned"
    ONGOING = "ongoing"
    FINISHED = "finished"


class JoinedVia(StrEnum):
    INITIAL = "initial"
    NEW_PLAYER = "new_player"
    TRANSFER = "transfer"
    RETURN = "return"
    CARRIED_OVER = "carried_over"
    ADMIN = "admin"


class LeftVia(StrEnum):
    TRANSFER = "transfer"
    RELEASE = "release"
    SEASON_END = "season_end"
    ADMIN = "admin"


class ApplicationType(StrEnum):
    NEW_PLAYER = "new_player"
    RETURN = "return"
    TRANSFER = "transfer"


class ApplicationStatus(StrEnum):
    AWAITING_CONSENT = "awaiting_consent"
    CONSENT_DECLINED = "consent_declined"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


# Заявки «на рассмотрении»: по одному игроку такая заявка может быть только одна (ТЗ, 6.2)
UNRESOLVED_APPLICATION_STATUSES = (
    ApplicationStatus.AWAITING_CONSENT,
    ApplicationStatus.CONSENT_DECLINED,
    ApplicationStatus.PENDING,
)


class MatchStatus(StrEnum):
    SCHEDULED = "scheduled"
    POSTPONED = "postponed"
    FINISHED = "finished"
    CANCELLED = "cancelled"


class ProtocolStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class TechnicalResult(StrEnum):
    HOME_WIN = "home_win"
    AWAY_WIN = "away_win"
    BOTH_LOSE = "both_lose"


class EventType(StrEnum):
    GOAL = "goal"
    PENALTY_GOAL = "penalty_goal"
    OWN_GOAL = "own_goal"
    YELLOW = "yellow"
    SECOND_YELLOW = "second_yellow"
    RED = "red"


class UserRole(StrEnum):
    ADMIN = "admin"
    REFEREE = "referee"
    CAPTAIN = "captain"
