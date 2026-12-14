"""Схемы главной страницы (ТЗ, раздел 5, п. 1, раздел 10).

Главная грузится одним запросом: текущий сезон (или последний, если текущего нет), ближайшие
матчи, последние результаты и краткие таблицы дивизионов (топ-5 строк каждой лиги сезона).
"""

from pydantic import BaseModel

from app.schemas.match import MatchListItem
from app.schemas.season import DivisionRef, SeasonListItem, TournamentRef
from app.schemas.tournament import StandingRowOut


class HomeLeagueStandings(BaseModel):
    """Краткая таблица лиги (дивизиона) для главной страницы (ТЗ, 5 п. 1): топ-5 строк."""

    tournament: TournamentRef
    division: DivisionRef | None = None
    standings: list[StandingRowOut]


class HomeOut(BaseModel):
    """Данные главной страницы (ТЗ, 5 п. 1).

    `season = None`, если сезонов нет вовсе; тогда остальные списки пусты.
    """

    season: SeasonListItem | None = None
    upcoming: list[MatchListItem]
    recent: list[MatchListItem]
    standings: list[HomeLeagueStandings]
