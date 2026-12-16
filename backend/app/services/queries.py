"""Выборки для публичных страниц (ТЗ, разделы 3.3, 3.7, 5, 7, задача 2.13).

Здесь собраны «читающие» запросы поверх сервисов: списки матчей с фильтрами и пагинацией, матчи
команды и игрока, заявка команды на сезон, текущий дивизион команды, текущая команда и капитанство
игрока, статистика команды в турнире и свободные агенты. Сервисы только читают данные.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from zoneinfo import ZoneInfo

from sqlalchemy import Date, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import NotFoundError
from app.models import (
    AwardType,
    Division,
    Match,
    MatchEvent,
    MatchLineup,
    MatchReferee,
    Player,
    Season,
    SquadMembership,
    Team,
    Tournament,
    TournamentTeam,
    User,
    Venue,
)
from app.models.enums import MatchStatus, ProtocolStatus, TournamentType
from app.services import awards, history
from app.services.schedule import get_match
from app.services.seasons import get_season
from app.services.standings import StandingRow, get_standings
from app.services.stats import PlayerStats, compute_stats, fold, get_leaders, rank_players
from app.services.tournaments import get_tournament

DEFAULT_LIMIT = 20
MATCH_PAGE_LIMIT = 20


class MatchOrder(StrEnum):
    """Порядок сортировки расписания и результатов по дате матча (задача 4.4).

    `asc` — от старых к новым (по умолчанию), `desc` — от новых к старым.
    """

    ASC = "asc"
    DESC = "desc"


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


@dataclass(frozen=True)
class TournamentTeamEntry:
    """Участник турнира: запись участия и сама команда (ТЗ, 5 п. 3)."""

    tournament_team: TournamentTeam
    team: Team


@dataclass(frozen=True)
class LeaderLine:
    """Строка рейтинга игрока: место, игрок, команда, значение и число игр (ТЗ, 7)."""

    place: int
    player: Player
    team: Team | None
    value: int
    games: int


@dataclass(frozen=True)
class TournamentLeaders:
    """Лидеры турнира по основным метрикам (ТЗ, 5 п. 3, 7): голы, передачи, «гол+пас»."""

    goals: list[LeaderLine]
    assists: list[LeaderLine]
    goal_contributions: list[LeaderLine]


@dataclass(frozen=True)
class MatchRow:
    """Матч со связанными сущностями для списков расписания и результатов (ТЗ, 5 п. 4)."""

    match: Match
    tournament: Tournament
    home_team: Team | None
    away_team: Team | None
    venue: Venue | None


@dataclass(frozen=True)
class MatchLineupEntry:
    """Игрок состава на матч: запись состава и сам игрок (ТЗ, 5 п. 5)."""

    lineup: MatchLineup
    player: Player


@dataclass(frozen=True)
class MatchEventEntry:
    """Событие матча с автором и ассистентом (ТЗ, 5 п. 5)."""

    event: MatchEvent
    player: Player
    assist: Player | None


@dataclass(frozen=True)
class MatchDetail:
    """Матч со всеми данными страницы матча (ТЗ, 5 п. 5)."""

    match: Match
    tournament: Tournament
    home_team: Team | None
    away_team: Team | None
    venue: Venue | None
    referees: list[User]  # судьи с аккаунтом (match_referee)
    lineups: list[MatchLineupEntry]
    events: list[MatchEventEntry]
    mvp: Player | None


@dataclass(frozen=True)
class PlayerTournamentStats:
    """Статистика игрока в одном турнире (ТЗ, 5 п. 8, 7)."""

    tournament: Tournament
    stats: PlayerStats


@dataclass(frozen=True)
class PlayerSeasonStats:
    """Статистика игрока за один сезон (ТЗ, 5 п. 8, 7)."""

    season: Season
    stats: PlayerStats


@dataclass(frozen=True)
class PlayerStatsReport:
    """Статистика игрока для страницы игрока (ТЗ, 5 п. 8): итог, по сезонам и по турнирам."""

    total: PlayerStats
    seasons: list[PlayerSeasonStats]
    tournaments: list[PlayerTournamentStats]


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
    protocol_status: ProtocolStatus | None = None,
    referee_id: int | None = None,
    referee: str | None = None,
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
    if protocol_status is not None:
        conditions.append(Match.protocol_status == protocol_status)
    if referee_id is not None:
        conditions.append(
            Match.id.in_(select(MatchReferee.match_id).where(MatchReferee.user_id == referee_id))
        )
    if referee is not None and referee.strip():
        conditions.append(
            func.lower(func.coalesce(Match.referee_name, "")).like(
                f"%{referee.strip().lower()}%"
            )
        )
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
    protocol_status: ProtocolStatus | None = None,
    referee_id: int | None = None,
    referee: str | None = None,
    order: MatchOrder = MatchOrder.ASC,
    limit: int = MATCH_PAGE_LIMIT,
    offset: int = 0,
) -> tuple[list[Match], int]:
    """Расписание и результаты с фильтрами (ТЗ, 3.7, 5 п. 4): список и общее число записей.

    Сортировка по дате матча (без даты — в конце), затем по id; направление задаёт `order`
    (по умолчанию от старых к новым, задача 4.4). Фильтр по датам считается по дате
    `scheduled_at` в часовом поясе лиги; матчи без даты при фильтре по датам не попадают.
    `protocol_status`, `referee_id` и `referee` (подстрока `referee_name`) — фильтры панели админа
    (задача 3.4).
    """
    conditions = _match_conditions(
        tournament_id=tournament_id,
        round_number=round_number,
        team_id=team_id,
        date_from=date_from,
        date_to=date_to,
        status=status,
        protocol_status=protocol_status,
        referee_id=referee_id,
        referee=referee,
    )
    stmt = select(Match)
    count_stmt = select(func.count()).select_from(Match)
    if season_id is not None:
        stmt = stmt.join(Tournament, Tournament.id == Match.tournament_id)
        count_stmt = count_stmt.join(Tournament, Tournament.id == Match.tournament_id)
        conditions.append(Tournament.season_id == season_id)

    if order == MatchOrder.DESC:
        order_by = (Match.scheduled_at.desc().nulls_last(), Match.id.desc())
    else:
        order_by = (Match.scheduled_at.asc().nulls_last(), Match.id)
    items = list(
        await session.scalars(
            stmt.where(*conditions).order_by(*order_by).limit(limit).offset(offset)
        )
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


async def list_player_matches(
    session: AsyncSession, player_id: int, *, limit: int = 10, offset: int = 0
) -> tuple[list[Match], int]:
    """Последние сыгранные матчи игрока (ТЗ, 5 п. 8, 7): список и общее число, от новых к старым.

    `limit` по умолчанию — 10 (раздел 7), пагинация — как у других списков.
    """
    conditions = (
        MatchLineup.player_id == player_id,
        Match.status == MatchStatus.FINISHED,
    )
    items = list(
        await session.scalars(
            select(Match)
            .join(MatchLineup, MatchLineup.match_id == Match.id)
            .where(*conditions)
            .order_by(Match.scheduled_at.desc().nulls_last(), Match.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    total = await session.scalar(
        select(func.count())
        .select_from(Match)
        .join(MatchLineup, MatchLineup.match_id == Match.id)
        .where(*conditions)
    )
    return items, total or 0


async def get_player_recent_matches(
    session: AsyncSession, player_id: int, *, limit: int = 10
) -> list[Match]:
    """Последние сыгранные матчи игрока (ТЗ, раздел 7): по 10 по умолчанию, от новых к старым."""
    items, _ = await list_player_matches(session, player_id, limit=limit)
    return items


async def list_recent_matches(
    session: AsyncSession, *, season_id: int | None = None, limit: int = 5
) -> list[Match]:
    """Последние сыгранные матчи лиги (главная страница, ТЗ, 5 п. 1): от новых к старым."""
    conditions: list = [Match.status == MatchStatus.FINISHED]
    stmt = select(Match)
    if season_id is not None:
        stmt = stmt.join(Tournament, Tournament.id == Match.tournament_id)
        conditions.append(Tournament.season_id == season_id)
    return list(
        await session.scalars(
            stmt.where(*conditions)
            .order_by(Match.scheduled_at.desc().nulls_last(), Match.id.desc())
            .limit(limit)
        )
    )


async def list_upcoming_matches(
    session: AsyncSession,
    *,
    season_id: int | None = None,
    limit: int = 5,
    now: datetime | None = None,
) -> list[Match]:
    """Ближайшие матчи лиги (главная страница, ТЗ, 5 п. 1): назначенные и перенесённые в будущем."""
    now = now or datetime.now(tz=ZoneInfo(settings.timezone))
    conditions: list = [
        Match.status.in_((MatchStatus.SCHEDULED, MatchStatus.POSTPONED)),
        Match.scheduled_at.is_not(None),
        Match.scheduled_at >= now,
    ]
    stmt = select(Match)
    if season_id is not None:
        stmt = stmt.join(Tournament, Tournament.id == Match.tournament_id)
        conditions.append(Tournament.season_id == season_id)
    return list(
        await session.scalars(
            stmt.where(*conditions).order_by(Match.scheduled_at, Match.id).limit(limit)
        )
    )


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


async def list_players(
    session: AsyncSession,
    *,
    search: str | None = None,
    free_agent: bool = False,
    limit: int = DEFAULT_LIMIT,
    offset: int = 0,
) -> tuple[list[Player], int]:
    """Игроки для страницы «Игроки» (ТЗ, 5 п. 8): поиск по ФИО и фильтр «свободный агент».

    Поиск без учёта регистра по подстроке в любом из частей ФИО; сортировка по ФИО.
    `free_agent=True` оставляет только игроков без активного членства. Список и всего.
    """
    conditions: list = []
    if free_agent:
        active = select(SquadMembership.player_id).where(SquadMembership.left_on.is_(None))
        conditions.append(Player.id.not_in(active))
    if search is not None and search.strip():
        pattern = f"%{search.strip().lower()}%"
        conditions.append(
            func.lower(Player.last_name).like(pattern)
            | func.lower(Player.first_name).like(pattern)
            | func.lower(func.coalesce(Player.middle_name, "")).like(pattern)
        )
    order = (func.lower(Player.last_name), func.lower(Player.first_name), Player.id)
    items = list(
        await session.scalars(
            select(Player).where(*conditions).order_by(*order).limit(limit).offset(offset)
        )
    )
    total = await session.scalar(select(func.count()).select_from(Player).where(*conditions))
    return items, total or 0


async def list_free_agents(
    session: AsyncSession, *, limit: int = DEFAULT_LIMIT, offset: int = 0
) -> tuple[list[Player], int]:
    """Свободные агенты: игроки без активного членства (ТЗ, раздел 5, п. 5). Список и всего."""
    return await list_players(session, free_agent=True, limit=limit, offset=offset)


async def get_player_stats_report(session: AsyncSession, player_id: int) -> PlayerStatsReport:
    """Статистика игрока для страницы игрока (ТЗ, 5 п. 8, 7).

    Итог за всё время, разбивка по сезонам и по турнирам. Учитываются только матчи `finished`
    без технического результата (`compute_stats`). Турниры упорядочены по сезону и id, сезоны —
    по дате начала.
    """
    raw = await compute_stats(session, player_id=player_id)
    total = fold(raw).get(player_id, PlayerStats(player_id))
    tournament_ids = {tournament_id for (_, tournament_id) in raw}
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
    season_ids = {tournament.season_id for tournament in tournaments.values()}
    seasons = (
        {
            season.id: season
            for season in await session.scalars(select(Season).where(Season.id.in_(season_ids)))
        }
        if season_ids
        else {}
    )

    ordered_tournaments = sorted(
        tournaments.values(), key=lambda item: (seasons[item.season_id].start_date, item.id)
    )
    by_tournament = [
        PlayerTournamentStats(tournament, raw[(player_id, tournament.id)])
        for tournament in ordered_tournaments
    ]

    per_season: dict[int, PlayerStats] = {}
    for tournament in tournaments.values():
        per_season.setdefault(tournament.season_id, PlayerStats(player_id)).add(
            raw[(player_id, tournament.id)]
        )
    by_season = [
        PlayerSeasonStats(seasons[season_id], per_season[season_id])
        for season_id in sorted(
            season_ids, key=lambda item: (seasons[item].start_date, item)
        )
    ]
    return PlayerStatsReport(total, by_season, by_tournament)


async def get_home_season(session: AsyncSession) -> Season | None:
    """Сезон для главной страницы (ТЗ, 5 п. 1): текущий, иначе — последний по дате начала.

    Если сезонов нет вовсе, возвращает None (главная отдаётся с пустыми данными).
    """
    season = await session.scalar(select(Season).where(Season.is_current))
    if season is not None:
        return season
    return await session.scalar(select(Season).order_by(Season.start_date.desc(), Season.id.desc()))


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


async def _merge_awards(
    session: AsyncSession,
    auto_awards: list[awards.AutoAward],
    manual_awards: list[history.PlayerAward],
) -> list[SeasonAward]:
    """Собирает личные награды одним списком (ТЗ, 5 п. 2, 7): автоматические и ручные.

    Автоматические награды — лучший бомбардир, лучший ассистент и лучший по «гол+пас» по
    завершённым лигам и кубку; ручные — записи `player_award`. В рамках одного турнира
    автоматические награды идут перед ручными, награды без турнира — в конце. Текст формирует
    фронтенд.
    """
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


async def get_season_awards_overview(
    session: AsyncSession, season_id: int
) -> list[SeasonAward]:
    """Личные награды сезона одним списком (ТЗ, 5 п. 2, 7)."""
    auto_awards = await awards.get_season_awards(session, season_id)
    manual_awards = await history.get_season_awards(session, season_id)
    return await _merge_awards(session, auto_awards, manual_awards)


async def get_player_awards_overview(
    session: AsyncSession, player_id: int
) -> list[SeasonAward]:
    """Личные награды игрока одним списком (ТЗ, 5 п. 8, 7): автоматические и ручные."""
    auto_awards = await awards.get_player_awards(session, player_id)
    manual_awards = await history.get_player_awards(session, player_id)
    return await _merge_awards(session, auto_awards, manual_awards)


# --- Турниры, матчи и команды для публичных страниц (задачи 3.2–3.4) --------------------------


async def load_teams(session: AsyncSession, team_ids: Iterable[int]) -> dict[int, Team]:
    """Команды по id одним запросом (пустой набор — пустой словарь)."""
    ids = {team_id for team_id in team_ids if team_id is not None}
    if not ids:
        return {}
    return {team.id: team for team in await session.scalars(select(Team).where(Team.id.in_(ids)))}


async def list_teams(
    session: AsyncSession,
    *,
    search: str | None = None,
    limit: int = DEFAULT_LIMIT,
    offset: int = 0,
) -> tuple[list[Team], int]:
    """Команды для страницы «Команды» (ТЗ, 5 п. 7): поиск по названию и короткому названию.

    Поиск без учёта регистра по подстроке; сортировка по названию. Возвращает список и всего.
    """
    conditions: list = []
    if search is not None and search.strip():
        pattern = f"%{search.strip().lower()}%"
        conditions.append(
            func.lower(Team.name).like(pattern) | func.lower(Team.short_name).like(pattern)
        )
    order = (func.lower(Team.name), Team.id)
    items = list(
        await session.scalars(
            select(Team).where(*conditions).order_by(*order).limit(limit).offset(offset)
        )
    )
    total = await session.scalar(select(func.count()).select_from(Team).where(*conditions))
    return items, total or 0


async def get_team_captain(session: AsyncSession, team: Team) -> Player | None:
    """Капитан команды как игрок (ТЗ, 4.2, 5 п. 7) или None, если капитан не назначен."""
    if team.captain_player_id is None:
        return None
    return await session.get(Player, team.captain_player_id)


async def list_tournament_teams(
    session: AsyncSession, tournament_id: int
) -> list[TournamentTeamEntry]:
    """Участники турнира с командами (ТЗ, 5 п. 3): по посеву, затем по названию команды."""
    rows = await session.execute(
        select(TournamentTeam, Team)
        .join(Team, Team.id == TournamentTeam.team_id)
        .where(TournamentTeam.tournament_id == tournament_id)
        .order_by(TournamentTeam.seed.asc().nulls_last(), func.lower(Team.name), Team.id)
    )
    return [TournamentTeamEntry(tournament_team, team) for tournament_team, team in rows]


async def get_bracket_matches(session: AsyncSession, tournament_id: int) -> list[Match]:
    """Матчи сетки кубка (ТЗ, 3.4, 5 п. 3) по раундам и слотам."""
    return list(
        await session.scalars(
            select(Match)
            .where(Match.tournament_id == tournament_id, Match.bracket_slot.is_not(None))
            .order_by(Match.round, Match.bracket_slot)
        )
    )



async def _player_teams(
    session: AsyncSession,
    player_ids: set[int],
    *,
    tournament_id: int | None = None,
    season_id: int | None = None,
) -> dict[int, int]:
    """Команда игрока — та, за которую он выходил на поле чаще всего (ТЗ, 7).

    Фильтр по турниру или сезону: для рейтингов турнира и сезона соответственно. Считаются
    только сыгранные матчи (`finished` без технического результата) — как в статистике.
    """
    if not player_ids:
        return {}
    conditions: list = [
        MatchLineup.player_id.in_(player_ids),
        Match.status == MatchStatus.FINISHED,
        Match.technical_result.is_(None),
    ]
    stmt = select(MatchLineup.player_id, MatchLineup.team_id, func.count()).join(
        Match, Match.id == MatchLineup.match_id
    )
    if tournament_id is not None:
        conditions.append(Match.tournament_id == tournament_id)
    elif season_id is not None:
        stmt = stmt.join(Tournament, Tournament.id == Match.tournament_id)
        conditions.append(Tournament.season_id == season_id)
    rows = await session.execute(
        stmt.where(*conditions).group_by(MatchLineup.player_id, MatchLineup.team_id)
    )
    best: dict[int, tuple[int, int]] = {}
    for player_id, team_id, count in rows:
        current = best.get(player_id)
        # Больше выходов; при равенстве — меньший team_id (детерминированно).
        if current is None or (count, -team_id) > (current[0], -current[1]):
            best[player_id] = (count, team_id)
    return {player_id: value[1] for player_id, value in best.items()}


async def get_tournament_leaders(
    session: AsyncSession, tournament_id: int, *, limit: int = 10
) -> TournamentLeaders:
    """Лидеры турнира по голам, передачам и «гол+пас» (ТЗ, 5 п. 3, 7).

    Один расчёт статистики турнира обслуживает все три метрики. Равные значения делят место,
    нулевые показатели в рейтинг не попадают (`rank_players`). Команда игрока — та, за которую
    он выходил на поле в этом турнире.
    """
    await get_tournament(session, tournament_id)
    items = list(fold(await compute_stats(session, tournament_id=tournament_id)).values())
    player_ids = {item.player_id for item in items}
    players = (
        {
            player.id: player
            for player in await session.scalars(select(Player).where(Player.id.in_(player_ids)))
        }
        if player_ids
        else {}
    )
    teams_of = await _player_teams(session, player_ids, tournament_id=tournament_id)
    teams = await load_teams(session, teams_of.values())

    def leaders(metric: str) -> list[LeaderLine]:
        ranked = rank_players(items, metric)[:limit]
        return [
            LeaderLine(
                place,
                players[item.player_id],
                teams.get(teams_of.get(item.player_id)),
                getattr(item, metric),
                item.games,
            )
            for place, item in ranked
        ]

    return TournamentLeaders(leaders("goals"), leaders("assists"), leaders("goal_contributions"))


async def get_stats_leaders(
    session: AsyncSession,
    metric: str,
    *,
    season_id: int | None = None,
    tournament_id: int | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[LeaderLine], int]:
    """Рейтинг игроков по показателю с фильтрами (ТЗ, раздел 7, ``GET /stats/leaders``).

    Место считает `stats.get_leaders` (равные значения делят место, нули не попадают); команда
    игрока — та, за которую он выходил на поле в этом турнире или сезоне. Возвращает строки
    страницы и общее число игроков с ненулевым показателем (`total` формата `Page`, задача 4.3).
    """
    ranked, total = await get_leaders(
        session,
        metric,
        season_id=season_id,
        tournament_id=tournament_id,
        limit=limit,
        offset=offset,
    )
    player_ids = {item.player_id for _, item in ranked}
    players = (
        {
            player.id: player
            for player in await session.scalars(select(Player).where(Player.id.in_(player_ids)))
        }
        if player_ids
        else {}
    )
    teams_of = await _player_teams(
        session, player_ids, tournament_id=tournament_id, season_id=season_id
    )
    teams = await load_teams(session, teams_of.values())
    lines = [
        LeaderLine(
            place,
            players[item.player_id],
            teams.get(teams_of.get(item.player_id)),
            getattr(item, metric),
            item.games,
        )
        for place, item in ranked
    ]
    return lines, total



async def collect_match_rows(session: AsyncSession, matches: Sequence[Match]) -> list[MatchRow]:
    """Догружает турнир, команды и площадку для списка матчей (ТЗ, 5 п. 4)."""
    if not matches:
        return []
    tournament_ids = {match.tournament_id for match in matches}
    team_ids = {
        team_id
        for match in matches
        for team_id in (match.home_team_id, match.away_team_id)
        if team_id is not None
    }
    venue_ids = {match.venue_id for match in matches if match.venue_id is not None}
    tournaments = {
        tournament.id: tournament
        for tournament in await session.scalars(
            select(Tournament).where(Tournament.id.in_(tournament_ids))
        )
    }
    teams = await load_teams(session, team_ids)
    venues = (
        {
            venue.id: venue
            for venue in await session.scalars(select(Venue).where(Venue.id.in_(venue_ids)))
        }
        if venue_ids
        else {}
    )
    return [
        MatchRow(
            match,
            tournaments[match.tournament_id],
            teams.get(match.home_team_id),
            teams.get(match.away_team_id),
            venues.get(match.venue_id) if match.venue_id is not None else None,
        )
        for match in matches
    ]



async def get_match_detail(session: AsyncSession, match_id: int) -> MatchDetail:
    """Матч со всеми данными страницы матча (ТЗ, 5 п. 5): составы, события, судьи, MVP."""
    match = await get_match(session, match_id)
    tournament = await session.get(Tournament, match.tournament_id)
    if tournament is None:
        raise NotFoundError("Турнир не найден", code="TOURNAMENT_NOT_FOUND")

    teams = await load_teams(
        session,
        [team_id for team_id in (match.home_team_id, match.away_team_id) if team_id is not None],
    )
    venue = await session.get(Venue, match.venue_id) if match.venue_id is not None else None

    referees = list(
        await session.scalars(
            select(User)
            .join(MatchReferee, MatchReferee.user_id == User.id)
            .where(MatchReferee.match_id == match.id)
            .order_by(User.id)
        )
    )
    lineup_rows = await session.execute(
        select(MatchLineup, Player)
        .join(Player, Player.id == MatchLineup.player_id)
        .where(MatchLineup.match_id == match.id)
        .order_by(
            MatchLineup.team_id,
            MatchLineup.shirt_number.asc().nulls_last(),
            func.lower(Player.last_name),
            Player.id,
        )
    )
    lineups = [MatchLineupEntry(lineup, player) for lineup, player in lineup_rows]

    events = list(
        await session.scalars(
            select(MatchEvent)
            .where(MatchEvent.match_id == match.id)
            .order_by(MatchEvent.minute.asc().nulls_last(), MatchEvent.id)
        )
    )
    event_player_ids = {event.player_id for event in events} | {
        event.assist_player_id for event in events if event.assist_player_id is not None
    }
    event_players = (
        {
            player.id: player
            for player in await session.scalars(select(Player).where(Player.id.in_(event_player_ids)))
        }
        if event_player_ids
        else {}
    )
    event_entries = [
        MatchEventEntry(
            event,
            event_players[event.player_id],
            event_players.get(event.assist_player_id) if event.assist_player_id is not None else None,
        )
        for event in events
    ]

    mvp = await session.get(Player, match.mvp_player_id) if match.mvp_player_id is not None else None
    return MatchDetail(
        match=match,
        tournament=tournament,
        home_team=teams.get(match.home_team_id),
        away_team=teams.get(match.away_team_id),
        venue=venue,
        referees=referees,
        lineups=lineups,
        events=event_entries,
        mvp=mvp,
    )

# --- Выборки для панелей капитана и судьи (ТЗ, разделы 4.3, 6.2, 8, 10; задачи 4.9–4.12) --------


@dataclass(frozen=True)
class PlayerSearchRow:
    """Игрок в поиске для заявок (ТЗ, 6.2): текущая команда или метка «свободный агент».

    Используется панелью капитана (`GET /captain/players/search`): команда и признак
    «легионер» нужны интерфейсу, чтобы подсказать тип заявки и заблокировать подачу.
    """

    player: Player
    team: Team | None
    is_free_agent: bool


async def get_active_squad(session: AsyncSession, team_id: int) -> list[SquadEntry]:
    """Текущий состав команды: активные членства (`left_on IS NULL`), ТЗ, 5 п. 7.

    Сезон не учитывается: у игрока в каждый момент есть не больше одного активного членства.
    Сортировка по ФИО игрока.
    """
    rows = await session.execute(
        select(SquadMembership, Player)
        .join(Player, Player.id == SquadMembership.player_id)
        .where(
            SquadMembership.team_id == team_id,
            SquadMembership.left_on.is_(None),
        )
        .order_by(
            func.lower(Player.last_name),
            func.lower(Player.first_name),
            SquadMembership.id,
        )
    )
    return [SquadEntry(membership, player) for membership, player in rows]


def _match_day(match: Match) -> date:
    """Дата матча в часовом поясе лиги (ТЗ, 3.7). Без даты — сегодняшняя."""
    if match.scheduled_at is None:
        return date.today()
    return match.scheduled_at.astimezone(ZoneInfo(settings.timezone)).date()


async def get_match_team_squad(
    session: AsyncSession, match_id: int, team_id: int
) -> list[SquadEntry]:
    """Заявка команды на дату матча: из кого выбирать состав (ТЗ, раздел 8).

    Учитываются членства `[joined_on, left_on)`, покрывающие дату матча. Нужна судье
    и капитану для формы состава (`GET /referee/matches/{id}`, `/captain/matches/{id}/lineup`).
    """
    match = await get_match(session, match_id)
    on = _match_day(match)
    rows = await session.execute(
        select(SquadMembership, Player)
        .join(Player, Player.id == SquadMembership.player_id)
        .where(
            SquadMembership.team_id == team_id,
            SquadMembership.joined_on <= on,
            (SquadMembership.left_on.is_(None)) | (SquadMembership.left_on > on),
        )
        .order_by(
            func.lower(Player.last_name),
            func.lower(Player.first_name),
            SquadMembership.id,
        )
    )
    return [SquadEntry(membership, player) for membership, player in rows]


async def list_team_open_matches(
    session: AsyncSession, team_id: int, *, limit: int = MATCH_PAGE_LIMIT, offset: int = 0
) -> tuple[list[Match], int]:
    """Матчи команды с незакрытым протоколом, будущие и прошедшие (ТЗ, 4.3; задача 4.12).

    Сортировка по дате матча (без даты — в конце), затем по id. Возвращает список и всего.
    """
    conditions = (
        (Match.home_team_id == team_id) | (Match.away_team_id == team_id),
        Match.protocol_status == ProtocolStatus.OPEN,
    )
    order = (Match.scheduled_at.asc().nulls_last(), Match.id)
    items = list(
        await session.scalars(
            select(Match).where(*conditions).order_by(*order).limit(limit).offset(offset)
        )
    )
    total = await session.scalar(select(func.count()).select_from(Match).where(*conditions))
    return items, total or 0


async def list_referee_matches(
    session: AsyncSession, user_id: int, *, limit: int = MATCH_PAGE_LIMIT, offset: int = 0
) -> tuple[list[Match], int]:
    """Назначенные судье матчи (ТЗ, раздел 4.3; задача 4.11).

    Сортировка по дате матча (без даты — в конце), затем по id. Возвращает список и всего.
    """
    stmt = (
        select(Match)
        .join(MatchReferee, MatchReferee.match_id == Match.id)
        .where(MatchReferee.user_id == user_id)
    )
    count_stmt = (
        select(func.count())
        .select_from(Match)
        .join(MatchReferee, MatchReferee.match_id == Match.id)
        .where(MatchReferee.user_id == user_id)
    )
    order = (Match.scheduled_at.asc().nulls_last(), Match.id)
    items = list(
        await session.scalars(stmt.order_by(*order).limit(limit).offset(offset))
    )
    total = await session.scalar(count_stmt)
    return items, total or 0


async def search_players_for_application(
    session: AsyncSession,
    *,
    search: str | None = None,
    limit: int = DEFAULT_LIMIT,
    offset: int = 0,
) -> tuple[list[PlayerSearchRow], int]:
    """Поиск игроков для заявок `return` и `transfer` (ТЗ, 6.2; задача 4.10).

    Поиск без учёта регистра по подстроке в любой части ФИО. Для каждого игрока возвращается
    его текущая команда (по активному членству) или метка «свободный агент». Сортировка по ФИО.
    """
    active_team = (
        select(SquadMembership.player_id, SquadMembership.team_id)
        .where(SquadMembership.left_on.is_(None))
        .subquery()
    )
    conditions: list = []
    if search is not None and search.strip():
        pattern = f"%{search.strip().lower()}%"
        conditions.append(
            func.lower(Player.last_name).like(pattern)
            | func.lower(Player.first_name).like(pattern)
            | func.lower(func.coalesce(Player.middle_name, "")).like(pattern)
        )
    order = (func.lower(Player.last_name), func.lower(Player.first_name), Player.id)
    rows = await session.execute(
        select(Player, Team)
        .outerjoin(active_team, active_team.c.player_id == Player.id)
        .outerjoin(Team, Team.id == active_team.c.team_id)
        .where(*conditions)
        .order_by(*order)
        .limit(limit)
        .offset(offset)
    )
    items = [
        PlayerSearchRow(player, team, is_free_agent=team is None) for player, team in rows
    ]
    total = await session.scalar(select(func.count()).select_from(Player).where(*conditions))
    return items, total or 0


# --- Выборки для панели админа (ТЗ, 4.1–4.3, 3.7; задачи 3.1–3.4) -------------------------------


@dataclass(frozen=True)
class AdminTeamRow:
    """Команда для списка панели админа (задача 3.1): команда, аккаунт и капитан."""

    team: Team
    account: User | None
    captain: Player | None


@dataclass(frozen=True)
class AdminPlayerRow:
    """Игрок для списка панели админа (задача 3.2): игрок и его текущая команда."""

    player: Player
    team: Team | None


@dataclass(frozen=True)
class AdminMatchRow:
    """Матч для списка панели админа (задача 3.4): строка расписания плюс судья с аккаунтом."""

    match_row: MatchRow
    protocol_status: ProtocolStatus
    referee: User | None


async def list_admin_teams(
    session: AsyncSession,
    *,
    search: str | None = None,
    limit: int = DEFAULT_LIMIT,
    offset: int = 0,
) -> tuple[list[AdminTeamRow], int]:
    """Команды для панели админа (задача 3.1): поиск по названию, логин аккаунта, капитан.

    Команда без аккаунта не встречается (аккаунт создаётся одной транзакцией, ТЗ, 4.1), но
    выборка его не требует: `account = None` допустим.
    """
    conditions: list = []
    if search is not None and search.strip():
        pattern = f"%{search.strip().lower()}%"
        conditions.append(
            func.lower(Team.name).like(pattern) | func.lower(Team.short_name).like(pattern)
        )
    order = (func.lower(Team.name), Team.id)
    rows = await session.execute(
        select(Team, User, Player)
        .outerjoin(User, User.team_id == Team.id)
        .outerjoin(Player, Player.id == Team.captain_player_id)
        .where(*conditions)
        .order_by(*order)
        .limit(limit)
        .offset(offset)
    )
    items = [AdminTeamRow(team, account, captain) for team, account, captain in rows]
    total = await session.scalar(select(func.count()).select_from(Team).where(*conditions))
    return items, total or 0


async def list_team_memberships_for_season(
    session: AsyncSession, team_id: int, season_id: int
) -> list[SquadEntry]:
    """Состав команды в сезоне для панели админа (задача 3.3).

    В отличие от `get_team_squad`, возвращает все членства сезона (и активные, и закрытые) —
    админу нужны даты и способы прихода и ухода. Сортировка по ФИО игрока.
    """
    rows = await session.execute(
        select(SquadMembership, Player)
        .join(Player, Player.id == SquadMembership.player_id)
        .where(
            SquadMembership.team_id == team_id,
            SquadMembership.season_id == season_id,
        )
        .order_by(
            func.lower(Player.last_name),
            func.lower(Player.first_name),
            SquadMembership.id,
        )
    )
    return [SquadEntry(membership, player) for membership, player in rows]


async def list_admin_players(
    session: AsyncSession,
    *,
    search: str | None = None,
    team_id: int | None = None,
    free_agent: bool = False,
    legionnaire: bool | None = None,
    limit: int = DEFAULT_LIMIT,
    offset: int = 0,
) -> tuple[list[AdminPlayerRow], int]:
    """Игроки для панели админа (задача 3.2): поиск по ФИО, команда, свободные, легионеры.

    `team_id` — игроки, состоящие в команде (активное членство); `free_agent=True` — без
    активного членства; `legionnaire` — фильтр по признаку. Сортировка по ФИО.
    """
    active_team = (
        select(SquadMembership.player_id, SquadMembership.team_id)
        .where(SquadMembership.left_on.is_(None))
        .subquery()
    )
    conditions: list = []
    if team_id is not None:
        conditions.append(active_team.c.team_id == team_id)
    if free_agent:
        conditions.append(active_team.c.team_id.is_(None))
    if legionnaire is not None:
        conditions.append(Player.is_legionnaire.is_(legionnaire))
    if search is not None and search.strip():
        pattern = f"%{search.strip().lower()}%"
        conditions.append(
            func.lower(Player.last_name).like(pattern)
            | func.lower(Player.first_name).like(pattern)
            | func.lower(func.coalesce(Player.middle_name, "")).like(pattern)
        )
    order = (func.lower(Player.last_name), func.lower(Player.first_name), Player.id)
    rows = await session.execute(
        select(Player, Team)
        .outerjoin(active_team, active_team.c.player_id == Player.id)
        .outerjoin(Team, Team.id == active_team.c.team_id)
        .where(*conditions)
        .order_by(*order)
        .limit(limit)
        .offset(offset)
    )
    items = [AdminPlayerRow(player, team) for player, team in rows]
    count_query = (
        select(func.count(func.distinct(Player.id)))
        .select_from(Player)
        .outerjoin(active_team, active_team.c.player_id == Player.id)
        .where(*conditions)
    )
    total = await session.scalar(count_query)
    return items, total or 0


async def get_player_memberships_admin(
    session: AsyncSession, player_id: int
) -> list[SquadMembership]:
    """История членств игрока для панели админа (задача 3.2): свежие сверху."""
    return list(
        await session.scalars(
            select(SquadMembership)
            .where(SquadMembership.player_id == player_id)
            .order_by(SquadMembership.joined_on.desc(), SquadMembership.id.desc())
        )
    )


async def list_admin_match_rows(
    session: AsyncSession,
    matches: Sequence[Match],
) -> list[AdminMatchRow]:
    """Строки списка матчей панели админа (задача 3.4): плюс протокол и судья с аккаунтом."""
    rows = await collect_match_rows(session, matches)
    if not matches:
        return []
    referee_rows = await session.execute(
        select(MatchReferee.match_id, User)
        .join(User, User.id == MatchReferee.user_id)
        .where(MatchReferee.match_id.in_([match.id for match in matches]))
        .order_by(MatchReferee.match_id, User.id)
    )
    referee_by_match: dict[int, User] = {}
    for match_id, user in referee_rows:
        referee_by_match.setdefault(match_id, user)
    return [
        AdminMatchRow(row, row.match.protocol_status, referee_by_match.get(row.match.id))
        for row in rows
    ]

