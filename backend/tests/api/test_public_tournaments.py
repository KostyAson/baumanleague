"""Публичное API турниров (ТЗ, разделы 3.3–3.5, 5 п. 3, 10; задача 3.2)."""

from app.models import MatchEvent, MatchLineup
from app.models.enums import EventType, TournamentStatus, TournamentType
from tests.conftest import Api
from tests.factories import (
    make_division,
    make_match,
    make_player,
    make_season,
    make_team,
    make_tournament,
)


async def test_tournament_detail(api: Api) -> None:
    session = api.session
    season = await make_season(session, is_current=True)
    division = await make_division(session, level=1)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, division=division, teams=[home, away])
    league.status = TournamentStatus.FINISHED
    league.winner_team_id = home.id
    await session.flush()

    response = await api.client.get(f"/api/v1/tournaments/{league.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "league" and body["status"] == "finished"
    assert body["rounds_count"] == 1
    assert body["division"] == {"id": division.id, "name": division.name, "level": 1}
    assert body["winner"] == {"id": home.id, "name": home.name, "short_name": home.short_name}
    assert {item["team"]["id"] for item in body["teams"]} == {home.id, away.id}
    assert all(item["seed"] is None and item["has_bye"] is False for item in body["teams"])


async def test_tournament_not_found(api: Api) -> None:
    response = await api.client.get("/api/v1/tournaments/999999")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "TOURNAMENT_NOT_FOUND"


async def test_standings_league_table(api: Api) -> None:
    session = api.session
    season = await make_season(session, is_current=True)
    division = await make_division(session, level=1)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, division=division, teams=[home, away])
    await make_match(session, league, home, away, home_score=2, away_score=1)

    response = await api.client.get(f"/api/v1/tournaments/{league.id}/standings")

    assert response.status_code == 200
    body = response.json()
    assert [row["team"]["id"] for row in body] == [home.id, away.id]
    assert body[0] == {
        "position": 1,
        "team": {"id": home.id, "name": home.name, "short_name": home.short_name},
        "played": 1,
        "won": 1,
        "drawn": 0,
        "lost": 0,
        "goals_for": 2,
        "goals_against": 1,
        "goal_difference": 1,
        "points": 3,
        "form": ["W"],
    }


async def test_standings_not_a_league(api: Api) -> None:
    session = api.session
    season = await make_season(session)
    cup = await make_tournament(session, season, type=TournamentType.CUP)

    response = await api.client.get(f"/api/v1/tournaments/{cup.id}/standings")

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "NOT_A_LEAGUE"


async def test_bracket_cup(api: Api) -> None:
    session = api.session
    season = await make_season(session)
    a, b, c, d = [await make_team(session) for _ in range(4)]
    cup = await make_tournament(session, season, type=TournamentType.CUP, teams=[a, b, c, d])
    await make_match(session, cup, a, b, round=1, bracket_slot=1)
    await make_match(session, cup, c, d, round=1, bracket_slot=2, home_score=3, away_score=0)
    await make_match(session, cup, None, None, round=2, bracket_slot=1)

    response = await api.client.get(f"/api/v1/tournaments/{cup.id}/bracket")

    assert response.status_code == 200
    rounds = response.json()["rounds"]
    assert [item["round"] for item in rounds] == [1, 2]
    assert [match["slot"] for match in rounds[0]["matches"]] == [1, 2]
    played = rounds[0]["matches"][1]
    assert played["home_score"] == 3 and played["away_score"] == 0
    assert played["status"] == "finished"
    final = rounds[1]["matches"][0]
    assert final["home_team"] is None and final["away_team"] is None


async def test_bracket_not_a_cup(api: Api) -> None:
    session = api.session
    season = await make_season(session)
    division = await make_division(session, level=1)
    league = await make_tournament(session, season, division=division)

    response = await api.client.get(f"/api/v1/tournaments/{league.id}/bracket")

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "NOT_A_CUP"


async def test_tournament_stats_leaders(api: Api) -> None:
    session = api.session
    season = await make_season(session)
    division = await make_division(session, level=1)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, division=division, teams=[home, away])
    scorer = await make_player(session, last_name="Голев")
    assister = await make_player(session, last_name="Пасов")
    match = await make_match(session, league, home, away, home_score=1, away_score=0)
    session.add_all(
        [
            MatchLineup(match_id=match.id, player_id=scorer.id, team_id=home.id),
            MatchLineup(match_id=match.id, player_id=assister.id, team_id=home.id),
            MatchEvent(
                match_id=match.id,
                team_id=home.id,
                type=EventType.GOAL,
                player_id=scorer.id,
                assist_player_id=assister.id,
            ),
        ]
    )
    await session.flush()

    response = await api.client.get(f"/api/v1/tournaments/{league.id}/stats")

    assert response.status_code == 200
    body = response.json()
    assert body["goals"][0] == {
        "place": 1,
        "player": {
            "id": scorer.id,
            "last_name": "Голев",
            "first_name": scorer.first_name,
            "middle_name": None,
        },
        "team": {"id": home.id, "name": home.name, "short_name": home.short_name},
        "value": 1,
        "games": 1,
    }
    assert [item["player"]["id"] for item in body["assists"]] == [assister.id]
    assert {item["player"]["id"] for item in body["goal_contributions"]} == {
        scorer.id,
        assister.id,
    }


async def test_tournament_stats_limit_validation(api: Api) -> None:
    session = api.session
    season = await make_season(session)
    division = await make_division(session, level=1)
    league = await make_tournament(session, season, division=division)

    for limit in (0, 200):
        response = await api.client.get(
            f"/api/v1/tournaments/{league.id}/stats", params={"limit": limit}
        )
        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "VALIDATION_ERROR"


async def test_tournament_stats_not_found(api: Api) -> None:
    response = await api.client.get("/api/v1/tournaments/999999/stats")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "TOURNAMENT_NOT_FOUND"

