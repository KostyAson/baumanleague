"""Построение сетки кубка целиком (ТЗ, 3.4)."""

import pytest

from app.core.errors import AppError
from app.services.bracket import BracketPlan, CupTeam, bracket_size, plan_bracket


def make_plan(count: int, priority: list[int] | None = None) -> BracketPlan:
    # команды 1..count идут по силе: меньший id сильнее; по 10 команд в дивизионе
    teams = [CupTeam(i, 1 + (i - 1) // 10, None, i) for i in range(1, count + 1)]
    return plan_bracket(teams, priority or [])


def test_full_bracket_without_byes() -> None:
    plan = make_plan(8)
    assert plan.size == 8 and plan.byes == frozenset()
    first = [m for m in plan.matches if m.round == 1]
    assert [(m.home_team_id, m.away_team_id) for m in first] == [(1, 8), (4, 5), (2, 7), (3, 6)]
    rounds = [m.round for m in plan.matches]
    assert (rounds.count(2), rounds.count(3)) == (2, 1)
    # следующие раунды пусты, пока нет победителей
    assert all(m.home_team_id is None and m.away_team_id is None for m in plan.matches if m.round > 1)


def test_byes_get_top_seeds_and_skip_first_round() -> None:
    plan = make_plan(6, priority=[5, 6])  # P = 8, B = 2
    assert plan.size == 8
    assert plan.byes == {5, 6}
    assert plan.seeds[5] == 1 and plan.seeds[6] == 2
    assert sorted(plan.seeds.values()) == [1, 2, 3, 4, 5, 6]
    first = [m for m in plan.matches if m.round == 1]
    assert len(first) == 2
    assert {t for m in first for t in (m.home_team_id, m.away_team_id)} == {1, 2, 3, 4}
    # команды без игры сразу стоят во втором раунде
    round2 = {m.slot: m for m in plan.matches if m.round == 2}
    assert round2[1].home_team_id == 5  # слот 1 первого раунда -> слот 1 второго
    assert round2[2].home_team_id == 6  # слот 3 первого раунда -> слот 2 второго


def test_byes_fall_back_to_strongest_teams() -> None:
    plan = make_plan(7)  # P = 8, B = 1, приоритетного списка нет
    assert plan.byes == {1}
    assert plan.seeds[1] == 1


def test_priority_defines_byes_and_rating_orders_seeds() -> None:
    plan = make_plan(30, priority=[30, 29])  # P = 32, B = 2
    assert plan.byes == {30, 29}
    # внутри команд без игры порядок по рейтингу силы: 29 сильнее 30
    assert plan.seeds[29] == 1 and plan.seeds[30] == 2
    # остальные команды ставятся по рейтингу
    assert [plan.seeds[i] for i in (1, 2, 3)] == [3, 4, 5]


def test_every_team_is_placed_once() -> None:
    plan = make_plan(22, priority=list(range(1, 11)))  # P = 32, B = 10
    placed: list[int] = []
    for m in plan.matches:
        if m.round == 1:
            placed += [m.home_team_id, m.away_team_id]
        elif m.round == 2:
            placed += [t for t in (m.home_team_id, m.away_team_id) if t is not None]
    assert sorted(placed) == list(range(1, 23))
    assert len([m for m in plan.matches if m.round == 1]) == 6  # N - P/2 игр в первом раунде


@pytest.mark.parametrize("n", [2, 3, 5, 9, 17, 22, 31, 32, 33])
def test_single_elimination_has_n_minus_one_matches(n: int) -> None:
    plan = make_plan(n)
    # каждая игра выбывает одну команду, а команды без игры проходят без матча
    assert len(plan.matches) == bracket_size(n) - 1 - len(plan.byes)


def test_final_is_single_match_in_last_round() -> None:
    plan = make_plan(22, priority=list(range(1, 11)))
    assert [m.slot for m in plan.matches if m.round == 4] == [1, 2]  # полуфиналы
    assert [m.slot for m in plan.matches if m.round == 5] == [1]  # финал


def test_two_teams_is_just_a_final() -> None:
    plan = make_plan(2)
    assert plan.size == 2
    assert [(m.round, m.home_team_id, m.away_team_id) for m in plan.matches] == [(1, 1, 2)]


def test_rejects_bad_input() -> None:
    with pytest.raises(AppError) as exc:
        plan_bracket([CupTeam(1, 1)])
    assert exc.value.code == "NOT_ENOUGH_TEAMS"
    with pytest.raises(AppError) as exc:
        plan_bracket([CupTeam(1, 1), CupTeam(1, 1)])
    assert exc.value.code == "DUPLICATE_TEAMS"
