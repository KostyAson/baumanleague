"""Схемы матчей для публичного API (ТЗ, разделы 3.7, 5 п. 4, 5, 10).

Список расписания и результатов и страница матча: команды, счёт, пенальти, технический результат,
дата, площадка, судьи, составы с отметкой вратаря, события с ассистентами и минутами, MVP.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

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


# --- Схемы панели админа (ТЗ, 3.7, 8, 10; задачи 4.7, 4.8) -------------------------------------


class MatchCreate(BaseModel):
    """Ручное создание матча админом. Команды необязательны (в кубке соперник может быть неизвестен)."""

    tournament_id: int
    round: int = Field(ge=1)
    home_team_id: int | None = None
    away_team_id: int | None = None
    scheduled_at: datetime | None = None
    venue_id: int | None = None
    external_id: str | None = None


class MatchUpdate(BaseModel):
    """Правка матча: дата, площадка, тур. `null` очищает значение (ТЗ, 3.7).

    `round: null` недопустим (422): тур — обязательное целое число, а не снятие поля.
    """

    scheduled_at: datetime | None = None
    venue_id: int | None = None
    round: int | None = Field(default=None, ge=1)

    @field_validator("round")
    @classmethod
    def _round_not_null(cls, value: int | None) -> int | None:
        if value is None:
            raise ValueError("round не может быть null")
        return value


class MatchAdminOut(BaseModel):
    """Матч в панели админа (задачи 4.7, 4.8)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tournament_id: int
    round: int
    bracket_slot: int | None = None
    home_team_id: int | None = None
    away_team_id: int | None = None
    scheduled_at: datetime | None = None
    venue_id: int | None = None
    status: MatchStatus
    protocol_status: ProtocolStatus
    home_score: int | None = None
    away_score: int | None = None
    home_penalties: int | None = None
    away_penalties: int | None = None
    technical_result: TechnicalResult | None = None
    mvp_player_id: int | None = None
    referee_name: str | None = None
    external_id: str | None = None


class MatchAdminListItem(MatchListItem):
    """Матч в списке панели админа (задача 3.4): строка расписания плюс протокол и судья.

    `referee` — назначенный на матч судья (первый по id) или `referee_name` архивного матча.
    """

    protocol_status: ProtocolStatus
    referee_name: str | None = None
    referee: RefereeOut | None = None


class MatchAdminDetail(MatchAdminOut):
    """Карточка матча в панели админа (задача 3.4): матч, судьи, составы, события.

    Формат совпадает со страницей матча (`MatchDetail`) плюс поля панели админа
    (`tournament_id`, `mvp_player_id`, `external_id`).
    """

    tournament: TournamentRef
    home_team: TeamRef | None = None
    away_team: TeamRef | None = None
    venue: VenueRef | None = None
    mvp: PlayerRef | None = None
    referees: list[RefereeOut]
    lineups: list[MatchTeamLineup]
    events: list[MatchEventOut]


class ScheduleGenerateRequest(BaseModel):
    """Генерация расписания лиги (ТЗ, 3.7)."""

    start_at: datetime | None = None
    interval_days: int = Field(default=7, ge=1)
    replace: bool = False


class PostponeRequest(BaseModel):
    """Перенос матча с необязательной новой датой (ТЗ, 3.7)."""

    scheduled_at: datetime | None = None


class BracketSlotUpdate(BaseModel):
    """Ручная правка пары в сетке кубка (ТЗ, 3.4). `null` очищает сторону."""

    home_team_id: int | None = None
    away_team_id: int | None = None


class LineupPlayerInput(BaseModel):
    """Игрок состава на матч: номер и отметка вратаря (ТЗ, раздел 8).

    Номер на футболке — 0..999, как ограничение БД `match_lineup.shirt_number` (задача 4.6).
    """

    player_id: int
    shirt_number: int | None = Field(default=None, ge=0, le=999)
    is_goalkeeper: bool = False


class LineupUpdate(BaseModel):
    """Полная замена состава одной команды (ТЗ, раздел 8)."""

    players: list[LineupPlayerInput]


class MatchEventInput(BaseModel):
    """Событие матча (ТЗ, раздел 8)."""

    type: EventType
    player_id: int
    assist_player_id: int | None = None
    minute: int | None = Field(default=None, ge=1, le=60)


class EventsUpdate(BaseModel):
    """Полная замена событий матча (ТЗ, раздел 8)."""

    events: list[MatchEventInput]


class ResultUpdate(BaseModel):
    """Счёт, пенальти и MVP матча (ТЗ, раздел 8)."""

    home_score: int = Field(ge=0)
    away_score: int = Field(ge=0)
    home_penalties: int | None = Field(default=None, ge=0)
    away_penalties: int | None = Field(default=None, ge=0)
    mvp_player_id: int | None = None


class TechnicalResultUpdate(BaseModel):
    """Технический результат или его снятие (`null`) (ТЗ, 3.6)."""

    technical_result: TechnicalResult | None = None


class RefereesUpdate(BaseModel):
    """Полная замена списка судей матча (ТЗ, 4.3)."""

    referee_ids: list[int]


class RefereesOut(BaseModel):
    """Назначенные судьи матча (задача 4.8)."""

    match_id: int
    referees: list[RefereeOut]


# --- Схемы панелей судьи и капитана (ТЗ, раздел 8, 4.3, 10; задачи 4.11, 4.12) -----------------


class SquadCandidatePlayer(BaseModel):
    """Игрок заявки команды на дату матча: из кого выбирать состав (ТЗ, раздел 8).

    Судья видит составы обеих команд, капитан — состав своей команды.
    """

    membership_id: int
    player: PlayerRef
    shirt_number: int | None = None
    photo_url: str | None = None


class TeamSquadCandidates(BaseModel):
    """Заявка команды на дату матча (ТЗ, раздел 8): команда и её игроки."""

    team: TeamRef
    players: list[SquadCandidatePlayer]


class RefereeMatchDetail(MatchDetail):
    """Протокол матча для судьи (ТЗ, раздел 4.3; задача 4.11).

    Дополняет страницу матча заявками обеих команд на дату матча (`squads`), чтобы судья мог
    выбрать составы, счёт, события, MVP и пенальти.
    """

    squads: list[TeamSquadCandidates]


class CaptainLineupOut(BaseModel):
    """Состав команды на матч в панели капитана (ТЗ, 4.3; задача 4.12).

    `locked = true` — менять состав нельзя (матч уже начался или протокол закрыт). `available` —
    игроки команды на дату матча, из кого можно собрать состав.
    """

    match_id: int
    team: TeamRef
    scheduled_at: datetime | None = None
    protocol_status: ProtocolStatus
    locked: bool
    lineup: list[MatchLineupPlayer]
    available: list[SquadCandidatePlayer]
