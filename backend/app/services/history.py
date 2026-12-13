"""История перемещений и титулы игрока, личные награды и трофеи команды (ТЗ, разделы 6.6, 7).

История строится из членства игрока (`squad_membership`), титулы — из побед команды в турнирах,
где игрок выходил на поле (`match_lineup`), трофеи команды — из `tournament.winner_team_id`.
Личные награды (`player_award`) ведёт админ.

Сервисы делают flush, но не commit: транзакцией управляет вызывающий код. Изменения наград
пишутся в аудит. Текст события формирует фронтенд, сервис отдаёт тип события и команды.
"""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.models import (
    Match,
    MatchLineup,
    PlayerAward,
    Season,
    SquadMembership,
    Team,
    Tournament,
)
from app.models.enums import JoinedVia, LeftVia, TournamentType
from app.services.audit import log_action
from app.services.catalog import get_award_type
from app.services.players import get_player
from app.services.seasons import get_season
from app.services.tournaments import get_tournament

# Отличает «аргумент не передан» от «передан None» при правке награды (снятие турнира/команды).
_UNSET: object = object()


class HistoryEventType(StrEnum):
    """Тип события истории перемещений (ТЗ, 6.6). Текст формирует фронтенд."""

    JOINED = "joined"  # Заявлен в команду to_team
    TRANSFER = "transfer"  # Переход: from_team → to_team
    RELEASED = "released"  # Покинул команду from_team
    RETURNED = "returned"  # Вернулся в лигу: команда to_team


@dataclass(frozen=True)
class HistoryTeam:
    id: int
    name: str
    short_name: str


@dataclass(frozen=True)
class HistoryEvent:
    date: date
    type: HistoryEventType
    from_team: HistoryTeam | None
    to_team: HistoryTeam | None


@dataclass(frozen=True)
class Trophy:
    """Победа команды в турнире (титул игрока или трофей команды)."""

    tournament_id: int
    name: str
    type: TournamentType
    season_id: int
    season_name: str
    team_id: int
    team_name: str


def _team_info(team: Team | None) -> HistoryTeam | None:
    if team is None:
        return None
    return HistoryTeam(team.id, team.name, team.short_name)

async def get_player_history(session: AsyncSession, player_id: int) -> list[HistoryEvent]:
    """История перемещений игрока по членству в командах (ТЗ, 6.6).

    События: первое появление («Заявлен в команду»), переход (по `previous_membership_id`),
    возвращение и исключение. Перенос в новый сезон (`carried_over`) и завершение сезона
    (`season_end`) отдельными событиями не показываются. Ответ — по датам от старых к новым.
    """
    memberships = list(
        await session.scalars(
            select(SquadMembership)
            .where(SquadMembership.player_id == player_id)
            .order_by(SquadMembership.joined_on, SquadMembership.id)
        )
    )
    by_id = {membership.id: membership for membership in memberships}
    team_ids = {membership.team_id for membership in memberships}
    team_ids |= {
        by_id[membership.previous_membership_id].team_id
        for membership in memberships
        if membership.previous_membership_id in by_id
    }
    teams = (
        {team.id: team for team in await session.scalars(select(Team).where(Team.id.in_(team_ids)))}
        if team_ids
        else {}
    )

    events: list[HistoryEvent] = []
    for membership in memberships:
        to_team = _team_info(teams.get(membership.team_id))
        if membership.joined_via == JoinedVia.TRANSFER:
            previous = (
                by_id.get(membership.previous_membership_id)
                if membership.previous_membership_id
                else None
            )
            events.append(
                HistoryEvent(
                    membership.joined_on,
                    HistoryEventType.TRANSFER,
                    _team_info(teams.get(previous.team_id)) if previous else None,
                    to_team,
                )
            )
        elif membership.joined_via == JoinedVia.RETURN:
            events.append(
                HistoryEvent(membership.joined_on, HistoryEventType.RETURNED, None, to_team)
            )
        elif membership.joined_via in (JoinedVia.INITIAL, JoinedVia.NEW_PLAYER, JoinedVia.ADMIN):
            events.append(
                HistoryEvent(membership.joined_on, HistoryEventType.JOINED, None, to_team)
            )
        # carried_over — перенос в новый сезон — событие не создаёт

        if membership.left_via in (LeftVia.RELEASE, LeftVia.ADMIN) and membership.left_on:
            events.append(
                HistoryEvent(membership.left_on, HistoryEventType.RELEASED, to_team, None)
            )
        # transfer (вторая половина перехода) и season_end событий не создают

    events.sort(key=lambda event: event.date)
    return events


async def get_player_titles(session: AsyncSession, player_id: int) -> list[Trophy]:
    """Титулы игрока: турниры, где победила команда, за которую он выходил на поле (ТЗ, 7)."""
    won_tournaments = (
        select(Tournament.id)
        .join(Match, Match.tournament_id == Tournament.id)
        .join(MatchLineup, MatchLineup.match_id == Match.id)
        .where(
            MatchLineup.player_id == player_id,
            MatchLineup.team_id == Tournament.winner_team_id,
        )
        .distinct()
    )
    rows = await session.execute(
        select(Tournament, Season, Team)
        .join(Season, Season.id == Tournament.season_id)
        .join(Team, Team.id == Tournament.winner_team_id)
        .where(Tournament.id.in_(won_tournaments))
        .order_by(Season.start_date, Tournament.id)
    )
    return [
        Trophy(
            tournament.id,
            tournament.name,
            tournament.type,
            season.id,
            season.name,
            team.id,
            team.name,
        )
        for tournament, season, team in rows
    ]


async def get_team_trophies(session: AsyncSession, team_id: int) -> list[Trophy]:
    """Трофеи команды: турниры, где `winner_team_id` — эта команда (ТЗ, 7)."""
    team = await session.get(Team, team_id)
    if team is None:
        raise NotFoundError("Команда не найдена", code="TEAM_NOT_FOUND")
    rows = await session.execute(
        select(Tournament, Season)
        .join(Season, Season.id == Tournament.season_id)
        .where(Tournament.winner_team_id == team_id)
        .order_by(Season.start_date, Tournament.id)
    )
    return [
        Trophy(
            tournament.id,
            tournament.name,
            tournament.type,
            season.id,
            season.name,
            team.id,
            team.name,
        )
        for tournament, season in rows
    ]


# --- Личные награды (player_award) -----------------------------------------------------------


async def get_player_award(session: AsyncSession, award_id: int) -> PlayerAward:
    award = await session.get(PlayerAward, award_id)
    if award is None:
        raise NotFoundError("Награда игрока не найдена", code="PLAYER_AWARD_NOT_FOUND")
    return award


async def _validate_award_refs(
    session: AsyncSession,
    *,
    award_type_id: int,
    season_id: int,
    player_id: int,
    tournament_id: int | None,
    team_id: int | None,
) -> None:
    await get_award_type(session, award_type_id)
    await get_season(session, season_id)
    await get_player(session, player_id)
    if tournament_id is not None:
        await get_tournament(session, tournament_id)
    if team_id is not None and await session.get(Team, team_id) is None:
        raise NotFoundError("Команда не найдена", code="TEAM_NOT_FOUND")


async def create_player_award(
    session: AsyncSession,
    *,
    award_type_id: int,
    season_id: int,
    player_id: int,
    tournament_id: int | None = None,
    team_id: int | None = None,
    actor_id: int | None = None,
) -> PlayerAward:
    """Личная награда игрока: создаёт админ (ТЗ, 7)."""
    await _validate_award_refs(
        session,
        award_type_id=award_type_id,
        season_id=season_id,
        player_id=player_id,
        tournament_id=tournament_id,
        team_id=team_id,
    )
    award = PlayerAward(
        award_type_id=award_type_id,
        season_id=season_id,
        player_id=player_id,
        tournament_id=tournament_id,
        team_id=team_id,
    )
    session.add(award)
    await session.flush()
    await log_action(
        session,
        actor_id,
        "player_award.create",
        "player_award",
        award.id,
        {
            "award_type_id": award_type_id,
            "season_id": season_id,
            "player_id": player_id,
            "tournament_id": tournament_id,
            "team_id": team_id,
        },
    )
    return award


async def update_player_award(
    session: AsyncSession,
    award_id: int,
    *,
    award_type_id: int | None = None,
    season_id: int | None = None,
    player_id: int | None = None,
    tournament_id: object = _UNSET,
    team_id: object = _UNSET,
    actor_id: int | None = None,
) -> PlayerAward:
    """Правка личной награды админом. `tournament_id`/`team_id` можно снять (`None`)."""
    award = await get_player_award(session, award_id)
    new_type = award.award_type_id if award_type_id is None else award_type_id
    new_season = award.season_id if season_id is None else season_id
    new_player = award.player_id if player_id is None else player_id
    new_tournament = award.tournament_id if tournament_id is _UNSET else tournament_id
    new_team = award.team_id if team_id is _UNSET else team_id
    await _validate_award_refs(
        session,
        award_type_id=new_type,
        season_id=new_season,
        player_id=new_player,
        tournament_id=new_tournament,
        team_id=new_team,
    )
    award.award_type_id = new_type
    award.season_id = new_season
    award.player_id = new_player
    award.tournament_id = new_tournament  # type: ignore[assignment]
    award.team_id = new_team  # type: ignore[assignment]
    await session.flush()
    await log_action(
        session,
        actor_id,
        "player_award.update",
        "player_award",
        award.id,
        {
            "award_type_id": new_type,
            "season_id": new_season,
            "player_id": new_player,
            "tournament_id": new_tournament,
            "team_id": new_team,
        },
    )
    return award


async def delete_player_award(
    session: AsyncSession, award_id: int, *, actor_id: int | None = None
) -> None:
    award = await get_player_award(session, award_id)
    player_id = award.player_id
    await session.delete(award)
    await session.flush()
    await log_action(
        session, actor_id, "player_award.delete", "player_award", award_id, {"player_id": player_id}
    )


async def get_player_awards(session: AsyncSession, player_id: int) -> list[PlayerAward]:
    """Личные награды игрока (ТЗ, раздел 5, п. 8)."""
    return list(
        await session.scalars(
            select(PlayerAward)
            .where(PlayerAward.player_id == player_id)
            .order_by(PlayerAward.season_id, PlayerAward.id)
        )
    )


async def get_season_awards(session: AsyncSession, season_id: int) -> list[PlayerAward]:
    """Личные награды сезона (ТЗ, раздел 5, п. 2)."""
    return list(
        await session.scalars(
            select(PlayerAward)
            .where(PlayerAward.season_id == season_id)
            .order_by(PlayerAward.award_type_id, PlayerAward.id)
        )
    )

