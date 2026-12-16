"""Схемы игроков для публичного API (ТЗ, раздел 5, п. 8, раздел 10, раздел 14 п. 7).

Список игроков с поиском, профиль игрока (текущая команда или свободный агент, признак «легионер»,
капитанство, титулы и личные награды), статистика игрока (за всё время, по сезонам и по турнирам),
последние матчи и история перемещений. Признак «легионер» публично показывается в профиле
игрока (ТЗ, раздел 14 п. 7); в списке игроков его нет.
"""

from datetime import date

from pydantic import BaseModel, ConfigDict

from app.models.enums import JoinedVia, LeftVia
from app.schemas.season import PlayerRef, SeasonAward, SeasonListItem, TeamRef, TournamentRef
from app.schemas.team import TrophyOut
from app.services.history import HistoryEventType


class PlayerListItem(BaseModel):
    """Игрок в списке (страница «Игроки», ТЗ, 5 п. 8). `birth_date` — только если заполнена."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    last_name: str
    first_name: str
    middle_name: str | None = None
    photo_url: str | None = None
    birth_date: date | None = None


class PlayerDetail(BaseModel):
    """Профиль игрока (ТЗ, 5 п. 8): команда или свободный агент, капитанство, титулы, награды.

    `team = None` означает «свободный агент», `captain_of` заполнен, если игрок — капитан команды.
    Признак «легионер» показывается публично в профиле игрока (ТЗ, раздел 14 п. 7).
    """

    id: int
    last_name: str
    first_name: str
    middle_name: str | None = None
    photo_url: str | None = None
    birth_date: date | None = None
    is_legionnaire: bool = False
    team: TeamRef | None = None
    captain_of: TeamRef | None = None
    titles: list[TrophyOut]
    awards: list[SeasonAward]


class PlayerStatsOut(BaseModel):
    """Показатели игрока (ТЗ, раздел 7). `conceded` и `clean_sheets` — только у вратаря."""

    games: int
    goals: int
    assists: int
    goal_contributions: int
    goals_per_game: float
    yellow_cards: int
    red_cards: int
    mvp: int
    conceded: int
    clean_sheets: int


class PlayerTournamentStatsOut(BaseModel):
    """Статистика игрока в одном турнире (ТЗ, 5 п. 8, 7)."""

    tournament: TournamentRef
    stats: PlayerStatsOut


class PlayerSeasonStatsOut(BaseModel):
    """Статистика игрока за один сезон (ТЗ, 5 п. 8, 7)."""

    season: SeasonListItem
    stats: PlayerStatsOut


class PlayerStatsReport(BaseModel):
    """Статистика игрока для страницы игрока (ТЗ, 5 п. 8): итог, по сезонам и по турнирам."""

    total: PlayerStatsOut
    by_season: list[PlayerSeasonStatsOut]
    by_tournament: list[PlayerTournamentStatsOut]


class HistoryEventOut(BaseModel):
    """Событие истории перемещений игрока (ТЗ, 6.6). Текст формирует фронтенд."""

    date: date
    type: HistoryEventType
    from_team: TeamRef | None = None
    to_team: TeamRef | None = None


# --- Схемы панели админа (ТЗ, 4.3, 6.2, 6.8, 6.10; задача 4.5) -------------------------------


class PlayerAdminOut(BaseModel):
    """Игрок в панели админа (задача 4.5): включает признак «легионер»."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    last_name: str
    first_name: str
    middle_name: str | None = None
    birth_date: date | None = None
    photo_url: str | None = None
    is_legionnaire: bool
    external_id: str | None = None


class PlayerAdminListItem(PlayerAdminOut):
    """Игрок в списке панели админа (задача 3.2): признак «легионер» и текущая команда.

    `team = None` означает «свободный агент».
    """

    team: TeamRef | None = None


class PlayerAdminMembership(BaseModel):
    """Членство игрока в истории (задача 3.2): команда, сезон, даты и способы прихода и ухода."""

    membership_id: int
    team: TeamRef
    season: SeasonListItem
    joined_on: date
    left_on: date | None = None
    joined_via: JoinedVia
    left_via: LeftVia | None = None
    shirt_number: int | None = None


class PlayerAdminDetail(PlayerAdminOut):
    """Карточка игрока в панели админа (задача 3.2): игрок, текущая команда, история, капитанство.

    `captain_of = None` — игрок не капитан ни одной команды.
    """

    team: TeamRef | None = None
    captain_of: TeamRef | None = None
    memberships: list[PlayerAdminMembership]


class PlayerCreate(BaseModel):
    """Создание игрока админом без заявки. Дубли по ФИО и дате рождения не блокируют создание."""

    last_name: str
    first_name: str
    middle_name: str | None = None
    birth_date: date | None = None
    photo_url: str | None = None
    is_legionnaire: bool = False
    external_id: str | None = None


class PlayerUpdate(BaseModel):
    """Правка ФИО и даты рождения игрока. Признак «легионер» меняется отдельным эндпоинтом."""

    last_name: str | None = None
    first_name: str | None = None
    middle_name: str | None = None
    birth_date: date | None = None


class LegionnaireUpdate(BaseModel):
    """Изменение признака «легионер» (ТЗ, 6.8)."""

    is_legionnaire: bool


class CreatedPlayerOut(BaseModel):
    """Созданный игрок и найденные возможные дубли (ТЗ, 6.2)."""

    player: PlayerAdminOut
    duplicates: list[PlayerAdminOut]


# --- Схемы панели капитана (ТЗ, 6.2, 6.8, 10; задача 4.10) -----------------------------------


class PlayerSearchItem(BaseModel):
    """Игрок в поиске для заявок `return` и `transfer` в панели капитана (ТЗ, 6.2; задача 4.10).

    Показываются текущая команда (или метка «свободный агент») и признак «легионер», чтобы
    интерфейс подсказал нужный тип заявки и заблокировал подачу на легионера (раздел 6.8).
    """

    player: PlayerRef
    team: TeamRef | None = None
    is_free_agent: bool
    is_legionnaire: bool = False
    photo_url: str | None = None
    birth_date: date | None = None
