"""Схемы турниров для публичного API (ТЗ, разделы 3.3–3.5, 5 п. 3, 10).

Страница турнира: сам турнир с участниками, таблица лиги, сетка кубка и лидеры турнира по
основным метрикам. Признак «легионер» и другие закрытые данные не показываются (ТЗ, раздел 14).
"""

from pydantic import BaseModel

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

    Матч со статусом `cancelled` и одной командой — проход без игры.
    """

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
