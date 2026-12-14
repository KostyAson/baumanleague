"""Выборки для публичных страниц (ТЗ, разделы 3.3, 3.7, 5, 7, задача 2.13).

Здесь собраны «читающие» запросы поверх сервисов: списки матчей с фильтрами и пагинацией, матчи
команды и игрока, заявка команды на сезон, текущий дивизион команды, текущая команда и капитанство
игрока, статистика команды в турнире и свободные агенты. Сервисы только читают данные.
"""

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from zoneinfo import ZoneInfo

from sqlalchemy import Date, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import (
    AwardType,
    Division,
    Match,
    MatchLineup,
    Player,
    Season,
    SquadMembership,
    Team,
    Tournament,
    TournamentTeam,
)
from app.models.enums import MatchStatus, TournamentType
from app.services import awards, history
from app.services.seasons import get_season
from app.services.standings import StandingRow, get_standings
from app.services.stats import PlayerStats, compute_stats, fold, rank_players
from app.services.tournaments import get_tournament

DEFAULT_LIMIT = 20
MATCH_PAGE_LIMIT = 20


@dataclass(frozen=True)
class SquadEntry:
    """Игрок заявки команды: членство и сам игрок."""

    membership: SquadMembership
    player: Player


@dataclass(frozen=True)
class PlayerStatLine:
    player: Player
    stats: PlayerStats


@dataclass(frozen=True)
class TeamTournamentStats:
    """Статистика команды в турнире: строка таблицы и лидеры команды (ТЗ, 7)."""

    standing: StandingRow | None
    top_scorers: list[PlayerStatLine]
    top_assists: list[PlayerStatLine]


class AwardSource(StrEnum):
    """Источник личной награды сезона (ТЗ, 5 п. 2, 7)."""

    AUTO = "auto"  # вычисляемая награда (лучший бомбардир и т.п., services/awards.py)
    MANUAL = "manual"  # ручная награда админа (player_award, services/history.py)


@dataclass(frozen=True)
class SeasonTournament:
    """Турнир сезона с дивизионом и победителем (для страницы сезона, ТЗ, 5 п. 2)."""

    tournament: Tournament
    division: Division | None
    winner: Team | None


@dataclass(frozen=True)
class SeasonAward:
    """Личная награда сезона: автоматическая или ручная, в одном списке (ТЗ, 5 п. 2, 7).

    У автоматических наград заполнены `category`, `value` и `games`, у ручных — `award_type`
    (название типа награды). Текст формирует фронтенд.
    """

    source: AwardSource
    player: Player
    team: Team | None
    tournament: Tournament | None
    category: str | None = None
    value: int | None = None
    games: int | None = None
    award_type: str | None = None


def _match_date():
    """Дата матча в часовом поясе лиги (ТЗ, 3.7) — для фильтров по датам."""
    return cast(func.timezone(settings.timezone, Match.scheduled_at), Date)


def _match_conditions(
    *,
    tournament_id: int | None,
    round_number: int | None,
    team_id: int | None,
    date_from: date | None,
    date_to: date | None,
    status: MatchStatus | None,
) -> list:
    conditions: list = []
    if tournament_id is not None:
        conditions.append(Match.tournament_id == tournament_id)
    if round_number is not None:
        conditions.append(Match.round == round_number)
    if team_id is not None:
        conditions.append((Match.home_team_id == team_id) | (Match.away_team_id == team_id))
    if status is not None:
        conditions.append(Match.status == status)
    if date_from is not None:
        conditions.append(_match_date() >= date_from)
    if date_to is not None:
        conditions.append(_match_date() <= date_to)
    return conditions


async def list_matches(
    session: AsyncSession,
    *,
    season_id: int | None = None,
    tournament_id: int | None = None,
    round_number: int | None = None,
    team_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    status: MatchStatus | None = None,
    limit: int = MATCH_PAGE_LIMIT,
    offset: int = 0,
) -> tuple[list[Match], int]:
    """Расписание и результаты с фильтрами (ТЗ, 3.7, 5 п. 4): список и общее число записей.

    Сортировка по дате матча (без даты — в конце), затем по id. Фильтр по датам считается по дате
    `scheduled_at` в часовом поясе лиги; матчи без даты при фильтре по датам не попадают.
    """
    conditions = _match_conditions(
        tournament_id=tournament_id,
        round_number=round_number,
        team_id=team_id,
        date_from=date_from,
        date_to=date_to,
        status=status,
    )
    stmt = select(Match)
    count_stmt = select(func.count()).select_from(Match)
    if season_id is not None:
        stmt = stmt.join(Tournament, Tournament.id == Match.tournament_id)
        count_stmt = count_stmt.join(Tournament, Tournament.id == Match.tournament_id)
        conditions.append(Tournament.season_id == season_id)

    order = (Match.scheduled_at.asc().nulls_last(), Match.id)
    items = list(
        await session.scalars(stmt.where(*conditions).order_by(*order).limit(limit).offset(offset))
    )
    total = await session.scalar(count_stmt.where(*conditions))
    return items, total or 0


async def get_team_recent_matches(
    session: AsyncSession, team_id: int, *, limit: int = 5, season_id: int | None = None
) -> list[Match]:
    """Последние сыгранные матчи команды (ТЗ, 5 п. 7): по дате от новых к старым."""
    conditions: list = [
        (Match.home_team_id == team_id) | (Match.away_team_id == team_id),
        Match.status == MatchStatus.FINISHED,
    ]
    stmt = select(Match)
    if season_id is not None:
        stmt = stmt.join(Tournament, Tournament.id == Match.tournament_id)
        conditions.append(Tournament.season_id == season_id)
    stmt = (
        stmt.where(*conditions)
        .order_by(Match.scheduled_at.desc().nulls_last(), Match.id.desc())
        .limit(limit)
    )
    return list(await session.scalars(stmt))


async def get_team_upcoming_matches(
    session: AsyncSession,
    team_id: int,
    *,
    limit: int = 5,
    season_id: int | None = None,
    now: datetime | None = None,
) -> list[Match]:
    """Ближайшие матчи команды (ТЗ, 5 п. 7): назначенные и перенесённые с датой в будущем."""
    now = now or datetime.now(tz=ZoneInfo(settings.timezone))
    conditions: list = [
        (Match.home_team_id == team_id) | (Match.away_team_id == team_id),
        Match.status.in_((MatchStatus.SCHEDULED, MatchStatus.POSTPONED)),
        Match.scheduled_at.is_not(None),
        Match.scheduled_at >= now,
    ]
    stmt = select(Match)
    if season_id is not None:
        stmt = stmt.join(Tournament, Tournament.id == Match.tournament_id)
        conditions.append(Tournament.season_id == season_id)
    stmt = stmt.where(*conditions).order_by(Match.scheduled_at, Match.id).limit(limit)
    return list(await session.scalars(stmt))


async def get_player_recent_matches(
    session: AsyncSession, player_id: int, *, limit: int = 10
) -> list[Match]:
    """Последние сыгранные матчи игрока (ТЗ, раздел 7): по 10 по умолчанию, от новых к старым."""
    stmt = (
        select(Match)
        .join(MatchLineup, MatchLineup.match_id == Match.id)
        .where(MatchLineup.player_id == player_id, Match.status == MatchStatus.FINISHED)
        .order_by(Match.scheduled_at.desc().nulls_last(), Match.id.desc())
        .limit(limit)
    )
    return list(await session.scalars(stmt))


async def get_team_squad(
    session: AsyncSession, team_id: int, season_id: int
) -> list[SquadEntry]:
    """Заявка команды на сезон (ТЗ, 5 п. 7).

    Для текущего сезона — активные членства (`left_on IS NULL`); для прошлого — все, кто состоял
    в команде в этом сезоне. Сортировка по ФИО игрока.
    """
    season = await get_season(session, season_id)
    conditions: list = [
        SquadMembership.team_id == team_id,
        SquadMembership.season_id == season_id,
    ]
    if season.is_current:
        conditions.append(SquadMembership.left_on.is_(None))
    rows = await session.execute(
        select(SquadMembership, Player)
        .join(Player, Player.id == SquadMembership.player_id)
        .where(*conditions)
        .order_by(
            func.lower(Player.last_name),
            func.lower(Player.first_name),
            SquadMembership.id,
        )
    )
    return [SquadEntry(membership, player) for membership, player in rows]


async def get_team_current_division(session: AsyncSession, team_id: int) -> Division | None:
    """Дивизион команды в текущем сезоне (ТЗ, 5 п. 7) или None, если сезона/лиги нет."""
    season = await session.scalar(select(Season).where(Season.is_current))
    if season is None:
        return None
    return await session.scalar(
        select(Division)
        .join(Tournament, Tournament.division_id == Division.id)
        .join(TournamentTeam, TournamentTeam.tournament_id == Tournament.id)
        .where(
            Tournament.season_id == season.id,
            Tournament.type == TournamentType.LEAGUE,
            TournamentTeam.team_id == team_id,
        )
    )


async def get_player_current_team(session: AsyncSession, player_id: int) -> Team | None:
    """Текущая команда игрока (ТЗ, 5 п. 8) или None, если он свободный агент."""
    return await session.scalar(
        select(Team)
        .join(SquadMembership, SquadMembership.team_id == Team.id)
        .where(SquadMembership.player_id == player_id, SquadMembership.left_on.is_(None))
    )


async def get_player_captain_of(session: AsyncSession, player_id: int) -> Team | None:
    """Команда, капитаном которой является игрок (ТЗ, 5 п. 8), или None."""
    return await session.scalar(select(Team).where(Team.captain_player_id == player_id))


async def get_team_tournament_stats(
    session: AsyncSession,
    team_id: int,
    tournament_id: int,
    *,
    leaders_limit: int = 5,
) -> TeamTournamentStats:
    """Статистика команды в турнире (ТЗ, 7): строка таблицы и лучшие бомбардиры и ассистенты.

    Строка таблицы есть только у лиги. Лидеры считаются по игрокам команды (фильтр `team_id` в
    `compute_stats`): только те, у кого показатель больше нуля.
    """
    tournament = await get_tournament(session, tournament_id)
    standing: StandingRow | None = None
    if tournament.type == TournamentType.LEAGUE:
        standing = next(
            (row for row in await get_standings(session, tournament_id) if row.team_id == team_id),
            None,
        )

    stats = fold(await compute_stats(session, tournament_id=tournament_id, team_id=team_id))
    player_ids = list(stats)
    players = (
        {
            player.id: player
            for player in await session.scalars(select(Player).where(Player.id.in_(player_ids)))
        }
        if player_ids
        else {}
    )

    def leaders(metric: str) -> list[PlayerStatLine]:
        ranked = rank_players(list(stats.values()), metric)[:leaders_limit]
        return [
            PlayerStatLine(players[item.player_id], item) for _, item in ranked
        ]

    return TeamTournamentStats(standing, leaders("goals"), leaders("assists"))


async def list_free_agents(
    session: AsyncSession, *, limit: int = DEFAULT_LIMIT, offset: int = 0
) -> tuple[list[Player], int]:
    """Свободные агенты: игроки без активного членства (ТЗ, раздел 5, п. 5). Список и всего."""
    active = select(SquadMembership.player_id).where(SquadMembership.left_on.is_(None))
    conditions: list = [Player.id.not_in(active)]
    order = (func.lower(Player.last_name), func.lower(Player.first_name), Player.id)
    items = list(
        await session.scalars(
            select(Player).where(*conditions).order_by(*order).limit(limit).offset(offset)
        )
    )
    total = await session.scalar(select(func.count()).select_from(Player).where(*conditions))
    return items, total or 0


async def list_seasons(
    session: AsyncSession, *, limit: int = DEFAULT_LIMIT, offset: int = 0
) -> tuple[list[Season], int]:
    """Список сезонов для страницы истории (ТЗ, 5 п. 2): от новых к старым, с пагинацией."""
    items = list(
        await session.scalars(
            select(Season)
            .order_by(Season.start_date.desc(), Season.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    total = await session.scalar(select(func.count()).select_from(Season))
    return items, total or 0


async def get_season_tournaments(
    session: AsyncSession, season_id: int
) -> list[SeasonTournament]:
    """Турниры сезона с дивизионом (для лиги) и победителем (ТЗ, 5 п. 2). Порядок — по id."""
    rows = await session.execute(
        select(Tournament, Division, Team)
        .select_from(Tournament)
        .outerjoin(Division, Division.id == Tournament.division_id)
        .outerjoin(Team, Team.id == Tournament.winner_team_id)
        .where(Tournament.season_id == season_id)
        .order_by(Tournament.id)
    )
    return [
        SeasonTournament(tournament, division, winner) for tournament, division, winner in rows
    ]


async def get_season_awards_overview(
    session: AsyncSession, season_id: int
) -> list[SeasonAward]:
    """Личные награды сезона одним списком (ТЗ, 5 п. 2, 7).

    Объединяет автоматические награды (лучший бомбардир, лучший ассистент и лучший по «гол+пас»
    по завершённым лигам и кубку) и ручные награды админа (`player_award`). В рамках одного
    турнира автоматические награды идут перед ручными; награды без турнира — в конце. Текст
    формирует фронтенд.
    """
    auto_awards = await awards.get_season_awards(session, season_id)
    manual_awards = await history.get_season_awards(session, season_id)

    player_ids = {award.player_id for award in auto_awards} | {
        award.player_id for award in manual_awards
    }
    team_ids = {award.team_id for award in auto_awards if award.team_id is not None} | {
        award.team_id for award in manual_awards if award.team_id is not None
    }
    tournament_ids = {award.tournament_id for award in auto_awards} | {
        award.tournament_id for award in manual_awards if award.tournament_id is not None
    }
    award_type_ids = {award.award_type_id for award in manual_awards}

    players = (
        {
            player.id: player
            for player in await session.scalars(select(Player).where(Player.id.in_(player_ids)))
        }
        if player_ids
        else {}
    )
    teams = (
        {team.id: team for team in await session.scalars(select(Team).where(Team.id.in_(team_ids)))}
        if team_ids
        else {}
    )
    tournaments = (
        {
            tournament.id: tournament
            for tournament in await session.scalars(
                select(Tournament).where(Tournament.id.in_(tournament_ids))
            )
        }
        if tournament_ids
        else {}
    )
    award_types = (
        {
            award_type.id: award_type
            for award_type in await session.scalars(
                select(AwardType).where(AwardType.id.in_(award_type_ids))
            )
        }
        if award_type_ids
        else {}
    )

    items: list[SeasonAward] = []
    for award in auto_awards:
        items.append(
            SeasonAward(
                source=AwardSource.AUTO,
                player=players[award.player_id],
                team=teams.get(award.team_id) if award.team_id is not None else None,
                tournament=tournaments.get(award.tournament_id),
                category=award.category.value,
                value=award.value,
                games=award.games,
            )
        )
    for award in manual_awards:
        items.append(
            SeasonAward(
                source=AwardSource.MANUAL,
                player=players[award.player_id],
                team=teams.get(award.team_id) if award.team_id is not None else None,
                tournament=tournaments.get(award.tournament_id) if award.tournament_id else None,
                award_type=award_types[award.award_type_id].name,
            )
        )
    items.sort(
        key=lambda item: (
            item.tournament is None,
            item.tournament.id if item.tournament is not None else 0,
            item.source == AwardSource.MANUAL,
        )
    )
    return items

