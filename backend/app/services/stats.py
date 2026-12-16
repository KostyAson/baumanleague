"""Статистика игроков (ТЗ, раздел 7). Не хранится, а считается из матчей и событий.

Учитываются только матчи `finished` без технического результата. Считаем в разрезе
(игрок, турнир), затем складываем: один набор запросов обслуживает и общую статистику,
и разбивку по турнирам, и рейтинги.
"""

from dataclasses import dataclass, field, fields

from sqlalchemy import Row, Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import Match, MatchEvent, MatchLineup, Tournament
from app.models.enums import EventType, MatchStatus

GOAL_TYPES = (EventType.GOAL, EventType.PENALTY_GOAL)  # автоголы и серия пенальти не в счёт
RED_TYPES = (EventType.RED, EventType.SECOND_YELLOW)  # вторая жёлтая равна красной

METRICS = (
    "goals",
    "assists",
    "goal_contributions",
    "mvp",
    "clean_sheets",
    "yellow_cards",
    "red_cards",
    "games",
)


@dataclass
class PlayerStats:
    player_id: int
    games: int = 0
    goals: int = 0
    assists: int = 0
    yellow_cards: int = 0
    red_cards: int = 0
    mvp: int = 0
    goalkeeper_games: int = 0
    conceded: int = 0  # только у вратаря
    clean_sheets: int = 0

    @property
    def goal_contributions(self) -> int:
        return self.goals + self.assists

    @property
    def goals_per_game(self) -> float:
        return round(self.goals / self.games, 2) if self.games else 0.0

    def add(self, other: "PlayerStats") -> None:
        for item in fields(self):
            if item.name != "player_id":
                setattr(self, item.name, getattr(self, item.name) + getattr(other, item.name))


@dataclass
class StatsBreakdown:
    total: PlayerStats
    by_tournament: dict[int, PlayerStats] = field(default_factory=dict)


def _eligible_matches(
    season_id: int | None, tournament_id: int | None, player_id: int | None = None
) -> Select:
    query = (
        select(
            Match.id,
            Match.tournament_id,
            Match.home_team_id,
            Match.away_team_id,
            Match.home_score,
            Match.away_score,
            Match.mvp_player_id,
        )
        .join(Tournament, Tournament.id == Match.tournament_id)
        .where(Match.status == MatchStatus.FINISHED, Match.technical_result.is_(None))
    )
    if player_id is not None:
        # Только матчи, где игрок выходил на поле: вне их у него нет ни игр, ни событий, ни MVP.
        query = query.where(
            Match.id.in_(select(MatchLineup.match_id).where(MatchLineup.player_id == player_id))
        )
    if season_id is not None:
        query = query.where(Tournament.season_id == season_id)
    if tournament_id is not None:
        query = query.where(Match.tournament_id == tournament_id)
    return query


def _goalkeeper_conceded(match: Row, team_id: int) -> int:
    """Голы соперника. Автоголы своей команды уже входят в счёт соперника."""
    against = match.away_score if team_id == match.home_team_id else match.home_score
    return against or 0


def _only(query: Select, column, player_id: int | None) -> Select:
    return query if player_id is None else query.where(column == player_id)


async def compute_stats(
    session: AsyncSession,
    *,
    player_id: int | None = None,
    season_id: int | None = None,
    tournament_id: int | None = None,
    team_id: int | None = None,
) -> dict[tuple[int, int], PlayerStats]:
    """Статистика в разрезе (игрок, турнир).

    `player_id` ограничивает расчёт одним игроком, `team_id` — игроками одной команды (нужно
    для статистики команды в турнире, задача 2.13).
    """
    matches = {
        row.id: row
        for row in await session.execute(_eligible_matches(season_id, tournament_id, player_id))
    }
    stats: dict[tuple[int, int], PlayerStats] = {}
    if not matches:
        return stats

    def get(pid: int, match_id: int) -> PlayerStats:
        key = (pid, matches[match_id].tournament_id)
        if key not in stats:
            stats[key] = PlayerStats(pid)
        return stats[key]

    lineups = _only(
        select(
            MatchLineup.match_id,
            MatchLineup.player_id,
            MatchLineup.team_id,
            MatchLineup.is_goalkeeper,
        ).where(MatchLineup.match_id.in_(matches)),
        MatchLineup.player_id,
        player_id,
    )
    lineups = _only(lineups, MatchLineup.team_id, team_id)
    for row in await session.execute(lineups):
        item = get(row.player_id, row.match_id)
        item.games += 1
        if row.is_goalkeeper:
            conceded = _goalkeeper_conceded(matches[row.match_id], row.team_id)
            item.goalkeeper_games += 1
            item.conceded += conceded
            item.clean_sheets += 1 if conceded == 0 else 0

    goals = _only(
        select(MatchEvent.match_id, MatchEvent.player_id, func.count())
        .where(MatchEvent.match_id.in_(matches), MatchEvent.type.in_(GOAL_TYPES))
        .group_by(MatchEvent.match_id, MatchEvent.player_id),
        MatchEvent.player_id,
        player_id,
    )
    goals = _only(goals, MatchEvent.team_id, team_id)
    for match_id, pid, count in await session.execute(goals):
        get(pid, match_id).goals += count

    cards = _only(
        select(
            MatchEvent.match_id,
            MatchEvent.player_id,
            func.count().filter(MatchEvent.type == EventType.YELLOW),
            func.count().filter(MatchEvent.type.in_(RED_TYPES)),
        )
        .where(MatchEvent.match_id.in_(matches))
        .group_by(MatchEvent.match_id, MatchEvent.player_id),
        MatchEvent.player_id,
        player_id,
    )
    cards = _only(cards, MatchEvent.team_id, team_id)
    for match_id, pid, yellow, red in await session.execute(cards):
        item = get(pid, match_id)
        item.yellow_cards += yellow
        item.red_cards += red

    assists = _only(
        select(MatchEvent.match_id, MatchEvent.assist_player_id, func.count())
        .where(
            MatchEvent.match_id.in_(matches),
            MatchEvent.assist_player_id.is_not(None),
            MatchEvent.type.in_(GOAL_TYPES),
        )
        .group_by(MatchEvent.match_id, MatchEvent.assist_player_id),
        MatchEvent.assist_player_id,
        player_id,
    )
    assists = _only(assists, MatchEvent.team_id, team_id)
    for match_id, pid, count in await session.execute(assists):
        get(pid, match_id).assists += count

    for match in matches.values():
        mvp = match.mvp_player_id
        if mvp is None or (player_id is not None and player_id != mvp):
            continue
        # При фильтре по команде MVP учитывается, только если он из состава этой команды
        if team_id is not None and (mvp, match.tournament_id) not in stats:
            continue
        get(mvp, match.id).mvp += 1
    return stats


def fold(stats: dict[tuple[int, int], PlayerStats]) -> dict[int, PlayerStats]:
    """Складывает разрез по турнирам в итог по игроку."""
    totals: dict[int, PlayerStats] = {}
    for (pid, _), item in stats.items():
        totals.setdefault(pid, PlayerStats(pid)).add(item)
    return totals


async def get_player_stats(
    session: AsyncSession,
    player_id: int,
    *,
    season_id: int | None = None,
    tournament_id: int | None = None,
) -> StatsBreakdown:
    """Итог и разбивка по турнирам; игрок без матчей получает нулевую статистику."""
    stats = await compute_stats(
        session, player_id=player_id, season_id=season_id, tournament_id=tournament_id
    )
    total = fold(stats).get(player_id, PlayerStats(player_id))
    return StatsBreakdown(total, {tid: item for (_, tid), item in stats.items()})


def rank_players(
    items: list[PlayerStats], metric: str
) -> list[tuple[int, PlayerStats]]:
    """Места по показателю: равные значения делят место (1, 2, 2, 4). Нули в рейтинг не попадают.

    Внутри равных значений: меньше игр (выше эффективность), затем по id для стабильности.
    """

    def value(item: PlayerStats) -> int:
        return getattr(item, metric)

    ordered = sorted(
        (i for i in items if value(i) > 0), key=lambda i: (-value(i), i.games, i.player_id)
    )
    ranked: list[tuple[int, PlayerStats]] = []
    place, previous = 0, None
    for index, item in enumerate(ordered, start=1):
        if value(item) != previous:
            place, previous = index, value(item)
        ranked.append((place, item))
    return ranked


async def get_leaders(
    session: AsyncSession,
    metric: str,
    *,
    season_id: int | None = None,
    tournament_id: int | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[tuple[int, PlayerStats]], int]:
    """Рейтинг игроков по показателю (`GET /stats/leaders`): страница и всего игроков.

    Возвращает места страницы и общее число строк рейтинга — игроков с ненулевым показателем
    (нули в рейтинг не попадают, `rank_players`). `total` нужен формату `Page` (задача 4.3).
    """
    if metric not in METRICS:
        raise AppError("UNKNOWN_METRIC", f"Неизвестный показатель. Доступны: {', '.join(METRICS)}")
    totals = fold(await compute_stats(session, season_id=season_id, tournament_id=tournament_id))
    ranked = rank_players(list(totals.values()), metric)
    return ranked[offset : offset + limit], len(ranked)
