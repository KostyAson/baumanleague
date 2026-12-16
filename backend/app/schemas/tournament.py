"""Схемы турниров для публичного API (ТЗ, разделы 3.3–3.5, 5 п. 3, 10).

Страница турнира: сам турнир с участниками, таблица лиги, сетка кубка и лидеры турнира по
основным метрикам. Признак «легионер» и другие закрытые данные не показываются (ТЗ, раздел 14).
"""

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import MatchStatus, TournamentStatus, TournamentType
from app.schemas.season import DivisionRef, PlayerRef, TeamRef


class TournamentTeamItem(BaseModel):
    """Участник турнира: команда, посев и признак прохода без игры (ТЗ, 3.4)."""

    team: TeamRef
    seed: int | None = None
    has_bye: bool = False


class TournamentDetail(BaseModel):
    """Страница турнира: тип, дивизион, статус, победитель и участники (ТЗ, 5 п. 3)."""

    id: int
    type: TournamentType
    name: str
    status: TournamentStatus
    rounds_count: int
    division: DivisionRef | None = None
    winner: TeamRef | None = None
    teams: list[TournamentTeamItem]


class StandingRowOut(BaseModel):
    """Строка турнирной таблицы (ТЗ, 3.3). `form` — последние 5 матчей: `W` / `D` / `L`."""

    position: int
    team: TeamRef
    played: int
    won: int
    drawn: int
    lost: int
    goals_for: int
    goals_against: int
    goal_difference: int
    points: int
    form: list[str]


class BracketMatchOut(BaseModel):
    """Матч сетки кубка (ТЗ, 3.4). Пустой слот — соперник ещё не определён.

    Матч со статусом `cancelled` и одной командой — проход без игры. `id` нужен панели админа,
    чтобы вызвать `PUT /admin/matches/{id}/bracket-slot` прямо из сетки (задача 3.5).
    """

    id: int
    slot: int
    home_team: TeamRef | None = None
    away_team: TeamRef | None = None
    home_score: int | None = None
    away_score: int | None = None
    home_penalties: int | None = None
    away_penalties: int | None = None
    status: MatchStatus


class BracketRoundOut(BaseModel):
    """Раунд сетки кубка: номер раунда и его матчи по слотам."""

    round: int
    matches: list[BracketMatchOut]


class TournamentBracket(BaseModel):
    """Сетка кубка по раундам (ТЗ, 3.4, 5 п. 3)."""

    rounds: list[BracketRoundOut]


class LeaderEntry(BaseModel):
    """Строка рейтинга игрока: место, игрок, команда, значение и число игр (ТЗ, 7)."""

    place: int
    player: PlayerRef
    team: TeamRef | None = None
    value: int
    games: int


class TournamentStats(BaseModel):
    """Лидеры турнира по основным метрикам (ТЗ, 5 п. 3, 7): голы, передачи, «гол+пас»."""

    goals: list[LeaderEntry]
    assists: list[LeaderEntry]
    goal_contributions: list[LeaderEntry]


# --- Схемы панели админа (ТЗ, 3.3–3.5, 10; задача 4.7) ----------------------------------------


class TournamentCreate(BaseModel):
    """Создание турнира: лига, кубок или суперкубок (ТЗ, 3.3–3.5)."""

    season_id: int
    type: TournamentType
    division_id: int | None = None
    name: str | None = None
    rounds_count: int = Field(default=1, ge=1)
    external_id: str | None = None


class TournamentUpdate(BaseModel):
    """Правка турнира: название, число кругов и статус (ТЗ, 2.1)."""

    name: str | None = None
    rounds_count: int | None = Field(default=None, ge=1)
    status: TournamentStatus | None = None


class TournamentAdminOut(BaseModel):
    """Турнир в панели админа (задача 4.7)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    season_id: int
    type: TournamentType
    division_id: int | None = None
    name: str
    rounds_count: int
    status: TournamentStatus
    winner_team_id: int | None = None
    external_id: str | None = None


class TournamentTeamCreate(BaseModel):
    """Добавление команды в турнир (ТЗ, 3.3, 3.4)."""

    team_id: int
    seed: int | None = None
    has_bye: bool = False
    tiebreak_override: int | None = None


class TournamentTeamUpdate(BaseModel):
    """Правка участия: посев, проход без игры, ручной тай-брейк (ТЗ, 3.3, 3.4)."""

    seed: int | None = None
    has_bye: bool = False
    tiebreak_override: int | None = None


class TournamentTeamAdminOut(BaseModel):
    """Участник турнира в панели админа (задача 4.7)."""

    model_config = ConfigDict(from_attributes=True)

    tournament_id: int
    team_id: int
    seed: int | None = None
    has_bye: bool
    tiebreak_override: int | None = None


class TournamentAdminDetail(TournamentAdminOut):
    """Страница турнира в панели админа: турнир и его участники."""

    teams: list[TournamentTeamAdminOut]


class SupercupParticipantsUpdate(BaseModel):
    """Ручная правка участников суперкубка (ТЗ, 3.5)."""

    home_team_id: int
    away_team_id: int


class WinnerUpdate(BaseModel):
    """Ручное назначение победителя турнира (ТЗ, 2.11)."""

    team_id: int
