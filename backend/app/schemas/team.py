"""Схемы команд для публичного API (ТЗ, раздел 5, п. 7, раздел 10).

Список команд с поиском, профиль команды (логотип, общее фото, капитан, текущий дивизион,
трофеи), заявка на сезон с номерами и матчи команды.
"""

from datetime import date

from pydantic import BaseModel, ConfigDict

from app.models.enums import TournamentType
from app.schemas.match import MatchListItem
from app.schemas.season import DivisionRef, PlayerRef, SeasonListItem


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
