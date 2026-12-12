"""Сетка Кубка специалистов: размер, схема посева, рейтинг, места без игры (ТЗ, 3.4)."""

import pytest

from app.services.bracket import (
    CupTeam,
    bracket_size,
    pick_bye_teams,
    rating_key,
    slot_seed_order,
)


def team(team_id: int, level: int, prev_level: int | None = None, prev_pos: int | None = None):
    return CupTeam(team_id, level, prev_level, prev_pos)


@pytest.mark.parametrize(
    ("n", "expected"), [(2, 2), (3, 4), (4, 4), (5, 8), (22, 32), (30, 32), (32, 32), (33, 64)]
)
def test_bracket_size(n: int, expected: int) -> None:
    assert bracket_size(n) == expected


def test_slot_seed_order() -> None:
    assert slot_seed_order(2) == [1, 2]
    assert slot_seed_order(4) == [1, 4, 2, 3]
    assert slot_seed_order(8) == [1, 8, 4, 5, 2, 7, 3, 6]
    assert slot_seed_order(32)[:4] == [1, 32, 16, 17]


@pytest.mark.parametrize("size", [4, 8, 16, 32, 64])
def test_top_seeds_meet_only_in_final(size: int) -> None:
    order = slot_seed_order(size)
    assert sorted(order) == list(range(1, size + 1))
    half = size // 2
    assert order.index(1) < half <= order.index(2)
    # в каждой паре первого раунда сумма номеров посева равна P + 1
    for i in range(0, size, 2):
        assert order[i] + order[i + 1] == size + 1


def test_rating_key_division_then_previous_division_then_position() -> None:
    a = team(1, 1, 1, 5)
    b = team(2, 1, 2, 1)  # тот же дивизион, но в прошлом сезоне играл ниже
    c = team(3, 2, 1, 1)  # дивизион ниже
    new = team(4, 1)  # новичок — последний в своём дивизионе
    assert sorted([c, new, b, a], key=rating_key) == [a, b, new, c]


def test_rating_key_position_within_previous_division() -> None:
    teams = [team(1, 2, 2, 7), team(2, 2, 2, 3), team(3, 2, 2, 5)]
    assert [t.team_id for t in sorted(teams, key=rating_key)] == [2, 3, 1]


def test_pick_bye_teams_priority_and_dedup() -> None:
    # команда 1 выиграла и лигу, и кубок: занимает одно место
    assert pick_bye_teams({1, 2, 3, 4, 5}, [1, 1, 2, 3], 3) == [1, 2, 3]


def test_pick_bye_teams_skips_non_participants() -> None:
    assert pick_bye_teams({2, 3, 4}, [1, 9, 2, 3, 4], 2) == [2, 3]


def test_pick_bye_teams_may_return_fewer() -> None:
    assert pick_bye_teams({2}, [1, 2], 3) == [2]
    assert pick_bye_teams({1, 2}, [1, 2], 0) == []
