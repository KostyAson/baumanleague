"""Личные награды игроков «на лету» (ТЗ, раздел 7).

Награды не хранятся в БД, а вычисляются из статистики завершённых турниров. Для каждой лиги
(дивизиона) и кубка это три категории: лучший бомбардир (голы), лучший ассистент (передачи) и
лучший по «гол+пас». При равном показателе выше ставится игрок с меньшим числом игр в этом турнире
(тай-брейк уже учтён в `stats.rank_players`). Награду получает только игрок с ненулевым показателем
и только за завершённый турнир. Текст формирует фронтенд (в том числе название турнира в нужном
падеже), сервис отдаёт категорию, турнир, сезон и значение. Ручные награды (`player_award`) ведёт
`history.py`.

Сервисы только читают данные. Лидеры выводятся из одного расчёта статистики на сезон, поэтому
стоимость не растёт с числом турниров.
"""

from collections import defaultdict
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Match, MatchLineup, Season, Team, Tournament
from app.models.enums import MatchStatus, TournamentStatus, TournamentType
from app.services.players import get_player
from app.services.seasons import get_season
from app.services.stats import PlayerStats, compute_stats, fold, rank_players
from app.services.tournaments import get_tournament


class AwardCategory(StrEnum):
    """Категория личной награды. Значения совпадают с метриками `stats` (ТЗ, 7)."""

    GOALS = "goals"
    ASSISTS = "assists"
    GOAL_CONTRIBUTIONS = "goal_contributions"


# Награды выдаются только в лигах и кубке (в суперкубке — нет).
AWARD_TOURNAMENT_TYPES = (TournamentType.LEAGUE, TournamentType.CUP)

_CATEGORY_ORDER = {category: index for index, category in enumerate(AwardCategory)}


@dataclass(frozen=True)
class AutoAward:
    """Вычисляемая личная награда игрока (ТЗ, 7). Текст формирует фронтенд."""

    tournament_id: int
    tournament_name: str
    tournament_type: TournamentType
    season_id: int
    season_name: str
    player_id: int
    team_id: int | None
    team_name: str | None
    category: AwardCategory
    value: int
    games: int


def _leaders(items: list[PlayerStats]) -> dict[AwardCategory, PlayerStats]:
    """Лучший игрок по каждой категории среди показателей одного турнира (нули не в счёт)."""
    leaders: dict[AwardCategory, PlayerStats] = {}
    for category in AwardCategory:
        ranked = rank_players(items, category.value)
        if ranked:
            leaders[category] = ranked[0][1]
    return leaders


async def _leaders_by_tournament(
    session: AsyncSession, season_id: int
) -> dict[int, dict[AwardCategory, PlayerStats]]:
    """Лидеры каждой категории по каждому турниру сезона. Один расчёт статистики на сезон."""
    stats = await compute_stats(session, season_id=season_id)
    by_tournament: dict[int, list[PlayerStats]] = defaultdict(list)
    for (_, tournament_id), item in stats.items():
        by_tournament[tournament_id].append(item)
    return {
        tournament_id: leaders
        for tournament_id, items in by_tournament.items()
        if (leaders := _leaders(items))
    }


async def _leaders_for_tournament(
    session: AsyncSession, tournament_id: int
) -> dict[AwardCategory, PlayerStats]:
    """Лидеры категорий одного турнира (один расчёт статистики турнира)."""
    items = list(fold(await compute_stats(session, tournament_id=tournament_id)).values())
    return _leaders(items)


async def _leading_teams(
    session: AsyncSession, pairs: set[tuple[int, int]]
) -> dict[tuple[int, int], int]:
    """Для пар (игрок, турнир) — команда с наибольшим числом его выходов на поле.

    Считаются только сыгранные матчи (`finished` без технического результата) — как в статистике.
    """
    if not pairs:
        return {}
    player_ids = {player_id for player_id, _ in pairs}
    tournament_ids = {tournament_id for _, tournament_id in pairs}
    rows = await session.execute(
        select(
            MatchLineup.player_id,
            Match.tournament_id,
            MatchLineup.team_id,
            func.count(),
        )
        .select_from(MatchLineup)
        .join(Match, Match.id == MatchLineup.match_id)
        .where(
            MatchLineup.player_id.in_(player_ids),
            Match.tournament_id.in_(tournament_ids),
            Match.status == MatchStatus.FINISHED,
            Match.technical_result.is_(None),
        )
        .group_by(MatchLineup.player_id, Match.tournament_id, MatchLineup.team_id)
    )
    best: dict[tuple[int, int], tuple[int, int]] = {}
    for player_id, tournament_id, team_id, count in rows:
        key = (player_id, tournament_id)
        current = best.get(key)
        # Больше выходов; при равенстве — меньший team_id (детерминированно).
        if current is None or (count, -team_id) > (current[0], -current[1]):
            best[key] = (count, team_id)
    return {key: value[1] for key, value in best.items()}


async def _build_awards(
    session: AsyncSession,
    leaders: dict[int, dict[AwardCategory, PlayerStats]],
    tournaments: dict[int, Tournament],
    seasons: dict[int, Season],
) -> list[AutoAward]:
    """Собирает награды из лидеров: добавляет команду игрока и данные турнира и сезона."""
    pairs = {
        (leader.player_id, tournament_id)
        for tournament_id, tournament_leaders in leaders.items()
        for leader in tournament_leaders.values()
    }
    teams_of = await _leading_teams(session, pairs)
    team_ids = set(teams_of.values())
    teams = (
        {team.id: team for team in await session.scalars(select(Team).where(Team.id.in_(team_ids)))}
        if team_ids
        else {}
    )

    awards: list[AutoAward] = []
    for tournament_id, tournament_leaders in leaders.items():
        tournament = tournaments[tournament_id]
        season = seasons[tournament.season_id]
        for category, leader in tournament_leaders.items():
            team = teams.get(teams_of.get((leader.player_id, tournament_id)))
            awards.append(
                AutoAward(
                    tournament.id,
                    tournament.name,
                    tournament.type,
                    season.id,
                    season.name,
                    leader.player_id,
                    team.id if team else None,
                    team.name if team else None,
                    category,
                    getattr(leader, category.value),
                    leader.games,
                )
            )
    awards.sort(
        key=lambda award: (
            seasons[award.season_id].start_date,
            award.tournament_id,
            _CATEGORY_ORDER[award.category],
        )
    )
    return awards


async def get_tournament_awards(session: AsyncSession, tournament_id: int) -> list[AutoAward]:
    """Личные награды турнира (ТЗ, 7). Для лиги и кубка — три категории.

    Пока турнир не завершён (или это суперкубок), наград нет.
    """
    tournament = await get_tournament(session, tournament_id)
    if (
        tournament.type not in AWARD_TOURNAMENT_TYPES
        or tournament.status != TournamentStatus.FINISHED
    ):
        return []
    leaders = await _leaders_by_tournament(session, tournament.season_id)
    if tournament.id not in leaders:
        return []
    season = await get_season(session, tournament.season_id)
    return await _build_awards(
        session,
        {tournament.id: leaders[tournament.id]},
        {tournament.id: tournament},
        {season.id: season},
    )


async def get_season_awards(session: AsyncSession, season_id: int) -> list[AutoAward]:
    """Личные награды сезона по всем завершённым лигам и кубку (ТЗ, раздел 5, п. 2)."""
    season = await get_season(session, season_id)
    tournaments = {
        tournament.id: tournament
        for tournament in await session.scalars(
            select(Tournament).where(
                Tournament.season_id == season_id,
                Tournament.type.in_(AWARD_TOURNAMENT_TYPES),
                Tournament.status == TournamentStatus.FINISHED,
            )
        )
    }
    if not tournaments:
        return []
    leaders = await _leaders_by_tournament(session, season_id)
    leaders = {tid: value for tid, value in leaders.items() if tid in tournaments}
    if not leaders:
        return []
    return await _build_awards(session, leaders, tournaments, {season.id: season})


async def get_player_awards(session: AsyncSession, player_id: int) -> list[AutoAward]:
    """Личные награды игрока (ТЗ, раздел 5, п. 8): только турниры, где он играл.

    Награда возможна только в завершённой лиге или кубке, где игрок выходил на поле. Берём именно
    такие турниры игрока и считаем лидеров один раз на турнир и только по категориям с ненулевым
    показателем игрока: лидером с нулём стать нельзя (`rank_players` отбрасывает нули). Это даёт
    тот же результат, что и пересчёт по всем сезонам, но без работы по «чужим» турнирам.
    """
    await get_player(session, player_id)
    tournaments = list(
        await session.scalars(
            select(Tournament)
            .join(Match, Match.tournament_id == Tournament.id)
            .join(MatchLineup, MatchLineup.match_id == Match.id)
            .where(
                MatchLineup.player_id == player_id,
                Tournament.type.in_(AWARD_TOURNAMENT_TYPES),
                Tournament.status == TournamentStatus.FINISHED,
            )
            .distinct()
            .order_by(Tournament.season_id, Tournament.id)
        )
    )
    if not tournaments:
        return []

    own = await compute_stats(session, player_id=player_id)
    leaders: dict[int, dict[AwardCategory, PlayerStats]] = {}
    for tournament in tournaments:
        own_stats = own.get((player_id, tournament.id))
        if own_stats is None:
            continue
        categories = {category for category in AwardCategory if getattr(own_stats, category.value) > 0}
        if not categories:
            continue
        tournament_leaders = await _leaders_for_tournament(session, tournament.id)
        selected = {
            category: leader
            for category, leader in tournament_leaders.items()
            if category in categories and leader.player_id == player_id
        }
        if selected:
            leaders[tournament.id] = selected
    if not leaders:
        return []

    season_ids = {tournament.season_id for tournament in tournaments}
    seasons = {
        season.id: season
        for season in await session.scalars(select(Season).where(Season.id.in_(season_ids)))
    }
    return await _build_awards(
        session, leaders, {tournament.id: tournament for tournament in tournaments}, seasons
    )

