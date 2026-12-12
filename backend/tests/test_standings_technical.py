"""Технические результаты и отбор матчей для таблицы (ТЗ, 3.6)."""

from app.models import Match
from app.models.enums import MatchStatus, TechnicalResult
from app.services.standings import build_standings, to_result


def match(**kw) -> Match:
    data = {
        "id": 1,
        "round": 1,
        "home_team_id": 1,
        "away_team_id": 2,
        "status": MatchStatus.FINISHED,
        "scheduled_at": None,
    }
    return Match(**(data | kw))


def test_regular_match() -> None:
    result = to_result(match(home_score=2, away_score=2))
    assert result is not None
    assert (result.home_for, result.home_against) == (2, 2)
    assert (result.home_points, result.away_points) == (1, 1)


def test_technical_win_is_five_nil_and_ignores_stored_score() -> None:
    result = to_result(
        match(technical_result=TechnicalResult.HOME_WIN, home_score=0, away_score=3)
    )
    assert result is not None
    assert (result.home_for, result.home_against) == (5, 0)
    assert (result.away_for, result.away_against) == (0, 5)
    assert (result.home_points, result.away_points) == (3, 0)

    away = to_result(match(technical_result=TechnicalResult.AWAY_WIN))
    assert away is not None
    assert (away.home_for, away.home_against, away.home_points) == (0, 5, 0)
    assert (away.away_for, away.away_against, away.away_points) == (5, 0, 3)


def test_both_lose_gives_zero_points_and_five_conceded_each() -> None:
    result = to_result(match(technical_result=TechnicalResult.BOTH_LOSE))
    assert result is not None
    assert (result.home_for, result.home_against, result.home_points) == (0, 5, 0)
    assert (result.away_for, result.away_against, result.away_points) == (0, 5, 0)

    rows = {r.team_id: r for r in build_standings([1, 2], [result])}
    for row in rows.values():
        assert (row.played, row.lost, row.points) == (1, 1, 0)
        assert (row.goals_for, row.goals_against, row.goal_difference) == (0, 5, -5)


def test_technical_result_counts_in_goal_difference() -> None:
    result = to_result(match(technical_result=TechnicalResult.HOME_WIN))
    assert result is not None
    rows = {r.team_id: r for r in build_standings([1, 2], [result])}
    assert rows[1].goal_difference == 5
    assert rows[2].goal_difference == -5


def test_unplayed_matches_are_ignored() -> None:
    for status in (MatchStatus.SCHEDULED, MatchStatus.POSTPONED, MatchStatus.CANCELLED):
        assert to_result(match(status=status, home_score=1, away_score=0)) is None
    assert to_result(match(home_score=None, away_score=None)) is None
    assert to_result(match(home_team_id=None, home_score=1, away_score=0)) is None
