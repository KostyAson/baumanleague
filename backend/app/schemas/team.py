"""Схемы команд для публичного API (ТЗ, раздел 5, п. 7, раздел 10).

Список команд с поиском, профиль команды (логотип, общее фото, капитан, текущий дивизион,
трофеи), заявка на сезон с номерами и матчи команды.
"""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import JoinedVia, LeftVia, TournamentType
from app.schemas.match import MatchListItem
from app.schemas.season import DivisionRef, PlayerRef, SeasonListItem, TeamRef, TournamentRef
from app.schemas.tournament import StandingRowOut


class TeamListItem(BaseModel):
    """Команда в списке (страница «Команды», ТЗ, 5 п. 7)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    short_name: str
    logo_url: str | None = None


class TrophyOut(BaseModel):
    """Трофей команды: призовое место в турнире (ТЗ, 7). Текст формирует фронтенд.

    В лигах учитываются 1-е, 2-е и 3-е места (`place`), в кубке и суперкубке — только победа.
    """

    tournament_id: int
    name: str
    type: TournamentType
    season_id: int
    season_name: str
    place: int


class TeamDetail(BaseModel):
    """Профиль команды (ТЗ, 5 п. 7): название, логотип, общее фото, капитан, дивизион, трофеи."""

    id: int
    name: str
    short_name: str
    logo_url: str | None = None
    photo_url: str | None = None
    captain: PlayerRef | None = None
    division: DivisionRef | None = None
    trophies: list[TrophyOut]


class SquadPlayer(BaseModel):
    """Игрок заявки команды (ТЗ, 5 п. 7): игрок, номер на футболке, фото и дата рождения.

    `birth_date` отдаётся, только если заполнена (ТЗ, раздел 11).
    """

    player: PlayerRef
    shirt_number: int | None = None
    photo_url: str | None = None
    birth_date: date | None = None


class TeamSquad(BaseModel):
    """Заявка команды на сезон (ТЗ, 5 п. 7): сезон и игроки с номерами."""

    season: SeasonListItem
    players: list[SquadPlayer]


class TeamMatches(BaseModel):
    """Матчи команды (ТЗ, 5 п. 7): последние сыгранные и ближайшие с датой в будущем."""

    recent: list[MatchListItem]
    upcoming: list[MatchListItem]


class TeamPlayerStatOut(BaseModel):
    """Игрок команды в списке лучших турнира (ТЗ, 7): игрок, значение показателя и число игр."""

    player: PlayerRef
    value: int
    games: int


class TeamTournamentStatsOut(BaseModel):
    """Статистика команды в турнире (ТЗ, раздел 7, задача 4.1).

    Строка турнирной таблицы есть только у лиги: у кубка и суперкубка `standing = None`.
    `top_scorers` и `top_assists` — лучшие бомбардиры и ассистенты команды (только ненулевые).
    """

    team: TeamRef
    tournament: TournamentRef
    standing: StandingRowOut | None = None
    top_scorers: list[TeamPlayerStatOut]
    top_assists: list[TeamPlayerStatOut]


# --- Схемы панели админа (ТЗ, 4.1, 4.2, 6.10, 10; задача 4.4) --------------------------------


class TeamCreate(BaseModel):
    """Создание команды. Аккаунт капитана создаётся автоматически в одной транзакции (ТЗ, 4.1)."""

    name: str
    short_name: str
    captain_player_id: int | None = None
    external_id: str | None = None


class TeamUpdate(BaseModel):
    """Правка команды админом: название и короткое название (задача 4.4)."""

    name: str | None = None
    short_name: str | None = None


class TeamCaptainUpdate(BaseModel):
    """Назначение, смена или снятие (`player_id = null`) капитана команды (ТЗ, 4.2)."""

    player_id: int | None = None


class TeamAdminOut(BaseModel):
    """Команда в панели админа (задача 4.4)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    short_name: str
    logo_url: str | None = None
    photo_url: str | None = None
    captain_player_id: int | None = None
    external_id: str | None = None


class CreatedTeamOut(TeamAdminOut):
    """Созданная команда и учётные данные аккаунта (показываются один раз)."""

    login: str
    password: str


class TeamAccountOut(BaseModel):
    """Аккаунт команды (роль `captain`) в панели админа (задача 4.4)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    login: str
    team_id: int | None = None
    full_name: str | None = None
    is_active: bool


class TeamAdminListItem(BaseModel):
    """Команда в списке панели админа (задача 3.1): команда, логин аккаунта, блокировка, капитан.

    `account_login` и `is_active` относятся к аккаунту команды (роль `captain`); аккаунт есть
    у каждой команды (создаётся одной транзакцией, ТЗ, 4.1).
    """

    id: int
    name: str
    short_name: str
    logo_url: str | None = None
    photo_url: str | None = None
    captain_player_id: int | None = None
    captain: PlayerRef | None = None
    external_id: str | None = None
    account_login: str | None = None
    is_active: bool = True


class TeamAdminSquadPlayer(BaseModel):
    """Игрок состава команды в панели админа (задача 3.3): членство, игрок, номер и способ прихода.

    `membership_id` нужен интерфейсу для `PATCH /admin/squads/{membership_id}`.
    """

    membership_id: int
    player: PlayerRef
    shirt_number: int | None = None
    photo_url: str | None = None
    birth_date: date | None = None
    is_legionnaire: bool = False
    joined_on: date
    left_on: date | None = None
    joined_via: JoinedVia
    left_via: LeftVia | None = None


class TeamAdminDetail(TeamAdminOut):
    """Карточка команды в панели админа (задача 3.1): команда, аккаунт, капитан, дивизион, состав.

    Состав — текущий (`GET /admin/teams/{id}/squad` без сезона): активные членства команды.
    """

    account: TeamAccountOut | None = None
    captain: PlayerRef | None = None
    division: DivisionRef | None = None
    players: list[TeamAdminSquadPlayer]


class TeamAdminSquad(BaseModel):
    """Состав команды на сезон в панели админа (задача 3.3): сезон и игроки с членством.

    Для текущего сезона — активные членства, для прошлого — все, кто состоял в команде.
    """

    season: SeasonListItem
    players: list[TeamAdminSquadPlayer]


# --- Схемы панели капитана (ТЗ, 4.1–4.3, 5 п. 7, 10; задача 4.9) ------------------------------


class CaptainSquadPlayer(BaseModel):
    """Игрок состава команды в панели капитана (ТЗ, 4.3; задача 4.9).

    Признак «легионер» показывается, чтобы интерфейс блокировал подачу заявки на легионера
    (раздел 6.8): у команды их не больше одного.
    """

    membership_id: int
    player: PlayerRef
    shirt_number: int | None = None
    photo_url: str | None = None
    birth_date: date | None = None
    is_legionnaire: bool = False


class CaptainTeamOut(BaseModel):
    """«Моя команда» в панели капитана (ТЗ, 4.3; задача 4.9): команда, дивизион, капитан, состав."""

    id: int
    name: str
    short_name: str
    logo_url: str | None = None
    photo_url: str | None = None
    captain: PlayerRef | None = None
    division: DivisionRef | None = None
    players: list[CaptainSquadPlayer]
