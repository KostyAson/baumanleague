"""Схемы сезонов для публичного API (ТЗ, раздел 5, п. 2, раздел 10).

Список сезонов и страница сезона: сам сезон, его турниры с дивизионом и победителем, а также
личные награды сезона. Признак «легионер» публично не показывается (ТЗ, раздел 14).
"""

from datetime import date

from pydantic import BaseModel, ConfigDict

from app.models.enums import SeasonHalf, TournamentStatus, TournamentType
from app.services.awards import AwardCategory
from app.services.queries import AwardSource


class SeasonListItem(BaseModel):
    """Сезон в списке (страница истории сезонов, ТЗ, 5 п. 2)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    year: int
    half: SeasonHalf
    name: str
    start_date: date
    end_date: date
    is_current: bool


class TeamRef(BaseModel):
    """Краткая ссылка на команду: id, название и короткое название."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    short_name: str


class DivisionRef(BaseModel):
    """Краткая ссылка на дивизион: id, название и уровень."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    level: int


class TournamentRef(BaseModel):
    """Краткая ссылка на турнир: id, название и тип."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    type: TournamentType


class PlayerRef(BaseModel):
    """Краткая ссылка на игрока: id и части ФИО (полное имя собирает фронтенд)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    last_name: str
    first_name: str
    middle_name: str | None = None


class SeasonTournament(BaseModel):
    """Турнир сезона с дивизионом и победителем (ТЗ, 5 п. 2). Победитель есть после завершения."""

    id: int
    type: TournamentType
    name: str
    status: TournamentStatus
    rounds_count: int
    division: DivisionRef | None = None
    winner: TeamRef | None = None


class SeasonAward(BaseModel):
    """Личная награда сезона (ТЗ, 5 п. 2, 7). Текст формирует фронтенд.

    `source = "auto"` — вычисляемая награда (заполнены `category`, `value`, `games`);
    `source = "manual"` — ручная награда админа (заполнено `award_type`).
    """

    source: AwardSource
    player: PlayerRef
    team: TeamRef | None = None
    tournament: TournamentRef | None = None
    category: AwardCategory | None = None
    value: int | None = None
    games: int | None = None
    award_type: str | None = None


class SeasonDetail(SeasonListItem):
    """Страница сезона: сезон, турниры с победителями и личные награды (ТЗ, 5 п. 2)."""

    tournaments: list[SeasonTournament]
    awards: list[SeasonAward]
