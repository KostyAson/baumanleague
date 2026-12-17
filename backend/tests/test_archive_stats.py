"""Поправка статистики из архива старого сайта (ТЗ, раздел 7; задача 5.0)."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ArchivePlayerStat
from app.models.enums import EventType
from app.services import archive_stats, queries
from app.services.stats import get_leaders
from tests.factories import make_player
from tests.helpers import expect_integrity_error
from tests.test_stats import World, world  # noqa: F401  (фикстура world)


async def test_set_stats_adjustment_upsert_is_idempotent(session: AsyncSession) -> None:
    player = await make_player(session)
    row = await archive_stats.set_stats_adjustment(
        session, player.id, games=3, goals=2, assists=1, yellow_cards=1, red_cards=0, conceded=5
    )
    assert (row.games, row.goals, row.assists, row.yellow_cards, row.red_cards, row.conceded) == (
        3,
        2,
        1,
        1,
        0,
        5,
    )
    # повторная запись обновляет, а не дублирует
    again = await archive_stats.set_stats_adjustment(session, player.id, games=7, goals=4)
    assert again.player_id == player.id
    assert (again.games, again.goals, again.assists) == (7, 4, 0)
    found = await archive_stats.get_stats_adjustments(session, [player.id])
    assert set(found) == {player.id}
    assert found[player.id].games == 7


async def test_get_stats_adjustments_all_and_by_ids(session: AsyncSession) -> None:
    p1, p2 = await make_player(session), await make_player(session)
    await archive_stats.set_stats_adjustment(session, p1.id, goals=1)
    await archive_stats.set_stats_adjustment(session, p2.id, goals=2)

    all_rows = await archive_stats.get_stats_adjustments(session)
    assert {p1.id, p2.id} <= set(all_rows)
    only_p1 = await archive_stats.get_stats_adjustments(session, [p1.id])
    assert set(only_p1) == {p1.id}
    assert await archive_stats.get_stats_adjustments(session, []) == {}


async def test_adjustment_is_non_negative(session: AsyncSession) -> None:
    player = await make_player(session)
    await expect_integrity_error(
        session, ArchivePlayerStat(player_id=player.id, games=0, goals=-1)
    )


async def test_player_stats_report_total_includes_adjustment(session: AsyncSession, world: World) -> None:
    w = world
    await w.play((2, 0), [(EventType.GOAL, w.h1, None), (EventType.GOAL, w.h1, None)])
    await archive_stats.set_stats_adjustment(
        session, w.h1.id, games=3, goals=2, assists=1, yellow_cards=2, red_cards=1, conceded=0
    )

    report = await queries.get_player_stats_report(session, w.h1.id)
    # total = протоколы (1 игра, 2 гола) + поправка (3 игры, 2 гола, 1 пас, 2 ЖК, 1 КК)
    assert report.total.games == 4
    assert report.total.goals == 4
    assert report.total.assists == 1
    assert report.total.yellow_cards == 2
    assert report.total.red_cards == 1
    # разбивки по сезонам и турнирам — только по протоколам
    assert report.seasons[0].stats.games == 1 and report.seasons[0].stats.goals == 2
    assert report.tournaments[0].stats.games == 1 and report.tournaments[0].stats.goals == 2


async def test_leaders_all_time_include_adjustment_filtered_do_not(
    session: AsyncSession, world: World
) -> None:
    w = world
    await w.play((1, 0), [(EventType.GOAL, w.h1, None)])
    await archive_stats.set_stats_adjustment(session, w.a1.id, goals=5)

    # без фильтров — поправка прибавляется: a1 (5 голов из архива) выше h1 (1 гол)
    leaders, total = await get_leaders(session, "goals")
    assert [(s.player_id, s.goals) for _, s in leaders][:2] == [(w.a1.id, 5), (w.h1.id, 1)]
    assert total == 2

    # с фильтром по сезону/турниру — только по протоколам (поправки нет)
    by_season, _ = await get_leaders(session, "goals", season_id=w.season.id)
    assert [(s.player_id, s.goals) for _, s in by_season] == [(w.h1.id, 1)]
    by_tournament, _ = await get_leaders(session, "goals", tournament_id=w.league.id)
    assert [(s.player_id, s.goals) for _, s in by_tournament] == [(w.h1.id, 1)]


async def test_adjustment_does_not_touch_mvp_clean_sheets_goalkeeper_games(
    session: AsyncSession, world: World
) -> None:
    w = world
    await w.play((2, 0), [(EventType.GOAL, w.h1, None), (EventType.GOAL, w.h1, None)], mvp=w.hgk)
    await archive_stats.set_stats_adjustment(session, w.hgk.id, games=2, goals=1, conceded=9)

    report = await queries.get_player_stats_report(session, w.hgk.id)
    # поправка не меняет MVP, сухие матчи и игры вратарём
    assert report.total.mvp == 1
    assert report.total.clean_sheets == 1
    assert report.total.goalkeeper_games == 1
    # но меняет игры/голы/пропущенные
    assert report.total.games == 3
    assert report.total.goals == 1
    assert report.total.conceded == 9
