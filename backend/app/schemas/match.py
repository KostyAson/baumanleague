"""Схемы матчей для публичного API (ТЗ, разделы 3.7, 5 п. 4, 5, 10).

Список расписания и результатов и страница матча: команды, счёт, пенальти, технический результат,
дата, площадка, судьи, составы с отметкой вратаря, события с ассистентами и минутами, MVP.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import EventType, MatchStatus, ProtocolStatus, TechnicalResult
from app.schemas.season import PlayerRef, TeamRef, TournamentRef


class VenueRef(BaseModel):
    """Краткая ссылка на площадку: id, название и адрес (ТЗ, 5 п. 5)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    address: str | None = None


class MatchListItem(BaseModel):
    """Матч в расписании или результатах (ТЗ, 3.7, 5 п. 4).

    Команды могут быть пустыми: в кубке соперник иногда ещё не определён.
    """

    id: int
    tournament: TournamentRef
    round: int
    home_team: TeamRef | None = None
    away_team: TeamRef | None = None
    scheduled_at: datetime | None = None
    venue: VenueRef | None = None
    status: MatchStatus
    home_score: int | None = None
    away_score: int | None = None
    home_penalties: int | None = None
    away_penalties: int | None = None
    technical_result: TechnicalResult | None = None


class MatchLineupPlayer(BaseModel):
    """Игрок состава на матч: игрок, номер и отметка вратаря (ТЗ, 5 п. 5, раздел 8)."""

    player: PlayerRef
    shirt_number: int | None = None
    is_goalkeeper: bool


class MatchTeamLineup(BaseModel):
    """Состав одной команды на матч (ТЗ, 5 п. 5)."""

    team: TeamRef
    players: list[MatchLineupPlayer]


class MatchEventOut(BaseModel):
    """Событие матча (ТЗ, 5 п. 5): тип, команда, игрок, ассистент и минута.

    Для автогола `team_id` — команда игрока, а гол идёт сопернику (ТЗ, раздел 8). Текст
    формирует фронтенд.
    """

    type: EventType
    team: TeamRef
    minute: int | None = None
    player: PlayerRef
    assist: PlayerRef | None = None


class RefereeOut(BaseModel):
    """Судья матча с аккаунтом (ТЗ, 5 п. 5). Логин публично не показывается."""

    id: int
    full_name: str | None = None


class MatchDetail(BaseModel):
    """Страница матча (ТЗ, 5 п. 5): команды, счёт, пенальти, технический результат, составы,
    события, судьи и MVP.

    Судья — либо назначенный аккаунт (`referees`), либо `referee_name` (архивный матч без
    аккаунта, ТЗ, раздел 14, вопрос 5).
    """

    id: int
    tournament: TournamentRef
    round: int
    bracket_slot: int | None = None
    home_team: TeamRef | None = None
    away_team: TeamRef | None = None
    scheduled_at: datetime | None = None
    venue: VenueRef | None = None
    status: MatchStatus
    protocol_status: ProtocolStatus
    home_score: int | None = None
    away_score: int | None = None
    home_penalties: int | None = None
    away_penalties: int | None = None
    technical_result: TechnicalResult | None = None
    mvp: PlayerRef | None = None
    referee_name: str | None = None
    referees: list[RefereeOut]
    lineups: list[MatchTeamLineup]
    events: list[MatchEventOut]
