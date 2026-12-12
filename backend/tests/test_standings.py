"""Таблица лиги: чистая логика без БД (ТЗ, 3.3 и 3.6). Ожидания посчитаны вручную."""

from itertools import count

from app.services.standings import MatchResult, StandingRow, build_standings

_seq = count(1)


def res(home: int, away: int, home_goals: int, away_goals: int, at: float | None = None) -> MatchResult:
    """Обычный результат матча. `at` — момент матча (для порядка формы)."""
    if home_goals > away_goals:
        points = (3, 0)
    elif home_goals < away_goals:
        points = (0, 3)
    else:
        points = (1, 1)
    key = (at if at is not None else float(next(_seq)), 1, next(_seq))
    return MatchResult(
        home, away, home_goals, away_goals, away_goals, home_goals, points[0], points[1], key
    )


def order(rows: list[StandingRow]) -> list[int]:
    return [row.team_id for row in rows]


def test_table_columns() -> None:
    rows = build_standings([1, 2, 3], [res(1, 2, 3, 1), res(2, 3, 0, 0), res(3, 1, 1, 2)])
    first = rows[0]
    assert first.team_id == 1
    assert (first.position, first.played, first.won, first.drawn, first.lost) == (1, 2, 2, 0, 0)
    assert (first.goals_for, first.goals_against) == (5, 2)
    assert (first.goal_difference, first.points) == (3, 6)
    # 2 и 3 по 1 очку, личная встреча 0:0, общая разница мячей лучше у команды 3 (-1 против -2)
    assert order(rows) == [1, 3, 2]
    assert [r.position for r in rows] == [1, 2, 3]


def test_team_without_matches_is_listed() -> None:
    rows = build_standings([1, 2, 3], [res(1, 2, 1, 0)])
    assert order(rows) == [1, 3, 2]
    assert rows[1].played == 0


def test_points_decide_before_goal_difference() -> None:
    # очки: 1 - 4, 2 - 3, 3 - 1; разница мячей: 1 - +1, 2 - +4, 3 - -5
    rows = build_standings([1, 2, 3], [res(1, 2, 1, 0), res(1, 3, 0, 0), res(2, 3, 5, 0)])
    assert order(rows) == [1, 2, 3]
    assert [r.points for r in rows] == [4, 3, 1]


def test_head_to_head_beats_overall_goal_difference() -> None:
    # 1 и 2 по 6 очков. Личную встречу выиграла команда 2, хотя разница мячей у команды 1
    # лучше (+9 против +1).
    results = [
        res(1, 2, 0, 1),
        res(1, 3, 9, 0),
        res(1, 4, 1, 0),
        res(2, 3, 1, 0),
        res(2, 4, 0, 1),
        res(3, 4, 0, 0),
    ]
    rows = build_standings([1, 2, 3, 4], results)
    assert [r.points for r in rows] == [6, 6, 4, 1]
    assert order(rows) == [2, 1, 4, 3]
    assert {r.team_id: r.goal_difference for r in rows}[1] > {r.team_id: r.goal_difference for r in rows}[2]


def test_mini_table_goal_difference_beats_overall() -> None:
    # 1, 2, 3 выигрывают друг у друга по кругу и у команды 4: по 6 очков.
    # В мини-таблице: 1 (+1), 3 (0), 2 (-1). По общей разнице порядок был бы 2, 1, 3.
    results = [
        res(1, 2, 2, 0),
        res(2, 3, 1, 0),
        res(3, 1, 1, 0),
        res(1, 4, 1, 0),
        res(3, 4, 1, 0),
        res(2, 4, 10, 0),
    ]
    assert order(build_standings([1, 2, 3, 4], results)) == [1, 3, 2, 4]


def test_mini_table_goals_for_after_goal_difference() -> None:
    # В мини-таблице у всех разница 0, решают забитые: 2 (4), 1 (3), 3 (2).
    # По общей разнице впереди была бы команда 3 (+10).
    results = [
        res(1, 2, 3, 2),
        res(2, 3, 2, 1),
        res(3, 1, 1, 0),
        res(1, 4, 1, 0),
        res(2, 4, 1, 0),
        res(3, 4, 10, 0),
    ]
    assert order(build_standings([1, 2, 3, 4], results)) == [2, 1, 3, 4]


def test_mini_table_rebuilt_only_from_remaining_teams() -> None:
    """Мини-таблица четырёх выделила команду 1, а 2, 3, 4 в ней равны (3 очка, -4, 3 забитых).
    Для них мини-таблица строится заново только из их матчей: 2 (+2), 4 (0), 3 (-2).
    Без пересчёта порядок был бы по id: 2, 3, 4.
    """
    results = [
        res(1, 2, 6, 0),
        res(1, 3, 4, 2),
        res(1, 4, 6, 2),
        res(2, 3, 3, 0),
        res(3, 4, 1, 0),
        res(4, 2, 1, 0),
    ]
    # команда 5 приносит командам 2, 3, 4 по 6 очков, чтобы все четверо шли с 9 очками
    for team in (2, 3, 4):
        results += [res(team, 5, 1, 0), res(5, team, 0, 1)]
    rows = build_standings([1, 2, 3, 4, 5], results)
    assert [r.points for r in rows] == [9, 9, 9, 9, 0]
    assert order(rows) == [1, 2, 4, 3, 5]


def test_manual_tiebreak_override_decides_full_tie() -> None:
    results = [res(1, 2, 1, 1)]
    assert order(build_standings([1, 2], results)) == [1, 2]
    assert order(build_standings([1, 2], results, {2: 1, 1: 2})) == [2, 1]
    # решение задано только для одной команды: она впереди команд без решения
    assert order(build_standings([1, 2], results, {2: 1})) == [2, 1]


def test_form_is_last_five_matches_in_date_order() -> None:
    scores = [(0, 1), (0, 1), (2, 0), (1, 1), (3, 0), (1, 0), (4, 0)]
    results = [res(1, 2, g1, g2, at=float(i)) for i, (g1, g2) in enumerate(scores)]
    results.reverse()  # порядок подачи не важен, форма строится по дате
    rows = {r.team_id: r for r in build_standings([1, 2], results)}
    assert rows[1].form == ["W", "D", "W", "W", "W"]
    assert rows[2].form == ["L", "D", "L", "L", "L"]
