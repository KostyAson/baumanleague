"""Схемы сезонов для публичного API (ТЗ, раздел 5, п. 2, раздел 10).

Список сезонов и страница сезона: сам сезон, его турниры с дивизионом и победителем, а также
личные награды сезона. Признак «легионер» в схемах сезона не показывается (он есть в профиле
игрока, `schemas/player.py`; ТЗ, раздел 14 п. 7).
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


# --- Схемы панели админа (ТЗ, 3.1, 6.2, 10; задача 4.3) --------------------------------------


class SeasonCreate(BaseModel):
    """Создание сезона. Имя по умолчанию строится из года и половины («Весна 2026»)."""

    year: int
    half: SeasonHalf
    start_date: date
    end_date: date
    name: str | None = None


class SeasonUpdate(BaseModel):
    """Правка сезона: год, половина, имя и даты (частично)."""

    year: int | None = None
    half: SeasonHalf | None = None
    name: str | None = None
    start_date: date | None = None
    end_date: date | None = None


class TransferWindowOut(BaseModel):
    """Трансферное окно сезона (ТЗ, 3.1, 6.2)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    season_id: int
    starts_on: date
    ends_on: date


class TransferWindowCreate(BaseModel):
    """Создание трансферного окна: даты внутри сезона, окна не пересекаются (ТЗ, 6.2)."""

    starts_on: date
    ends_on: date


class TransferWindowUpdate(BaseModel):
    """Правка трансферного окна: даты (частично)."""

    starts_on: date | None = None
    ends_on: date | None = None


class SeasonOpenedOut(BaseModel):
    """Ответ «Открыть сезон» (ТЗ, 6.7): сезон и число перенесённых игроков."""

    season: SeasonListItem
    carried_over: int
