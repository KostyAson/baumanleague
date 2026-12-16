"""Статистика: какие матчи учитываются, фильтры и рейтинги (ТЗ, раздел 7)."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.enums import EventType, MatchStatus, TechnicalResult, TournamentType
from app.services.stats import PlayerStats, get_leaders, get_player_stats, rank_players
from tests.factories import make_season, make_tournament
from tests.test_stats import World, world  # noqa: F401  (фикстура world)


async def test_technical_results_are_excluded(session: AsyncSession, world: World) -> None:
    w = world
    await w.play(
        (5, 0), [(EventType.GOAL, w.h1, None)], technical_result=TechnicalResult.HOME_WIN
    )
    stats = (await get_player_stats(session, w.h1.id)).total
    assert (stats.games, stats.goals) == (0, 0)
    assert (await get_player_stats(session, w.agk.id)).total.conceded == 0


async def test_unfinished_matches_are_excluded(session: AsyncSession, world: World) -> None:
    w = world
    for status in (MatchStatus.POSTPONED, MatchStatus.CANCELLED, MatchStatus.SCHEDULED):
        await w.play((1, 0), [(EventType.GOAL, w.h1, None)], status=status)
    assert (await get_player_stats(session, w.h1.id)).total.games == 0


async def test_player_without_matches_has_zero_stats(session: AsyncSession, world: World) -> None:
    stats = await get_player_stats(session, world.h1.id)
    assert stats.total == PlayerStats(world.h1.id)
    assert stats.total.goals_per_game == 0.0 and stats.by_tournament == {}


async def test_breakdown_by_tournament_and_filters(session: AsyncSession, world: World) -> None:
    w = world
    cup = await make_tournament(session, w.season, type=TournamentType.CUP)
    await w.play((1, 0), [(EventType.GOAL, w.h1, None)])
    league_id = w.league.id
    w.league = cup
    await w.play((2, 0), [(EventType.GOAL, w.h1, None), (EventType.GOAL, w.h1, None)])

    stats = await get_player_stats(session, w.h1.id)
    assert stats.total.goals == 3
    assert {tid: s.goals for tid, s in stats.by_tournament.items()} == {league_id: 1, cup.id: 2}

    only_cup = await get_player_stats(session, w.h1.id, tournament_id=cup.id)
    assert only_cup.total.goals == 2 and set(only_cup.by_tournament) == {cup.id}

    other_season = await make_season(session)
    assert (await get_player_stats(session, w.h1.id, season_id=other_season.id)).total.games == 0
    assert (await get_player_stats(session, w.h1.id, season_id=w.season.id)).total.goals == 3


async def test_leaders_ranking_with_shared_places(session: AsyncSession, world: World) -> None:
    w = world
    await w.play(
        (3, 0),
        [(EventType.GOAL, w.h1, w.h2), (EventType.GOAL, w.h1, None), (EventType.GOAL, w.h2, w.h1)],
    )
    await w.play((2, 1), [(EventType.GOAL, w.h2, None), (EventType.GOAL, w.a1, None)])
    await w.session.flush()

    goals, total = await get_leaders(session, "goals")
    assert [(place, s.player_id, s.goals) for place, s in goals] == [
        (1, w.h1.id, 2),
        (1, w.h2.id, 2),
        (3, w.a1.id, 1),
    ]
    # total — число игроков с ненулевым показателем, а не размер страницы (задача 4.3)
    assert total == 3
    # h1: 2 гола + 1 пас, h2: 2 гола + 1 пас -> делят первое место; a1 (1 гол) — третий
    contributions, contributions_total = await get_leaders(session, "goal_contributions")
    assert [(p, s.player_id, s.goal_contributions) for p, s in contributions] == [
        (1, w.h1.id, 3),
        (1, w.h2.id, 3),
        (3, w.a1.id, 1),
    ]
    assert contributions_total == 3
    # сухой матч (3:0) у вратаря хозяев; во втором матче он пропустил 1
    clean_sheets, clean_sheets_total = await get_leaders(session, "clean_sheets")
    assert [(p, s.player_id) for p, s in clean_sheets] == [(1, w.hgk.id)]
    assert clean_sheets_total == 1
    # лимит и смещение: total отражает весь рейтинг, а не страницу
    page, page_total = await get_leaders(session, "goals", limit=1)
    assert len(page) == 1 and page_total == 3
    second_page, _ = await get_leaders(session, "goals", offset=2)
    assert [p for p, _ in second_page] == [3]


async def test_unknown_metric(session: AsyncSession) -> None:
    with pytest.raises(AppError) as exc:
        await get_leaders(session, "height")
    assert exc.value.code == "UNKNOWN_METRIC"


def test_rank_players_skips_zero_and_breaks_ties_by_games() -> None:
    a = PlayerStats(1, games=5, goals=3)
    b = PlayerStats(2, games=3, goals=3)
    c = PlayerStats(3, games=1, goals=0)
    assert [(p, s.player_id) for p, s in rank_players([a, b, c], "goals")] == [(1, 2), (1, 1)]
