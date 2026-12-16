"""Публичное API статистики (ТЗ, раздел 7, 10; задача 3.6)."""

from app.models import MatchEvent, MatchLineup
from app.models.enums import EventType
from tests.conftest import Api
from tests.factories import (
    make_division,
    make_match,
    make_player,
    make_season,
    make_team,
    make_tournament,
)


async def _build_league(api: Api):
    session = api.session
    season = await make_season(session, is_current=True)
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
    return season, league, home, scorer, assister


async def test_stats_leaders_by_tournament(api: Api) -> None:
    _, league, home, scorer, _ = await _build_league(api)

    response = await api.client.get(
        "/api/v1/stats/leaders", params={"metric": "goals", "tournament": league.id}
    )

    assert response.status_code == 200
    body = response.json()
    # Формат Page (задача 4.3): total — игроки с ненулевым показателем
    assert (body["total"], body["limit"], body["offset"]) == (1, 20, 0)
    assert body["items"] == [
        {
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
    ]


async def test_stats_leaders_by_season_and_metric(api: Api) -> None:
    season, _, _, scorer, assister = await _build_league(api)

    response = await api.client.get(
        "/api/v1/stats/leaders", params={"metric": "goals", "season": season.id}
    )
    assert [item["player"]["id"] for item in response.json()["items"]] == [scorer.id]

    response = await api.client.get(
        "/api/v1/stats/leaders", params={"metric": "assists", "season": season.id}
    )
    assert [item["player"]["id"] for item in response.json()["items"]] == [assister.id]


async def test_stats_leaders_pagination(api: Api) -> None:
    session = api.session
    season = await make_season(session, is_current=True)
    division = await make_division(session, level=1)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, division=division, teams=[home, away])
    top = await make_player(session, last_name="Первый")
    second = await make_player(session, last_name="Второй")
    match = await make_match(session, league, home, away, home_score=3, away_score=0)
    session.add_all(
        [
            MatchLineup(match_id=match.id, player_id=top.id, team_id=home.id),
            MatchLineup(match_id=match.id, player_id=second.id, team_id=home.id),
            MatchEvent(match_id=match.id, team_id=home.id, type=EventType.GOAL, player_id=top.id),
            MatchEvent(
                match_id=match.id, team_id=home.id, type=EventType.PENALTY_GOAL, player_id=top.id
            ),
            MatchEvent(match_id=match.id, team_id=home.id, type=EventType.GOAL, player_id=second.id),
        ]
    )
    await session.flush()

    response = await api.client.get(
        "/api/v1/stats/leaders",
        params={"metric": "goals", "season": season.id, "limit": 1, "offset": 1},
    )

    body = response.json()
    # total — весь рейтинг (два игрока с голами), хотя на странице один
    assert (body["total"], body["limit"], body["offset"]) == (2, 1, 1)
    assert len(body["items"]) == 1
    assert body["items"][0]["place"] == 2 and body["items"][0]["player"]["id"] == second.id


async def test_stats_leaders_empty(api: Api) -> None:
    season = await make_season(api.session, is_current=True)

    response = await api.client.get(
        "/api/v1/stats/leaders", params={"metric": "goals", "season": season.id}
    )

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "limit": 20, "offset": 0}


async def test_stats_leaders_unknown_metric(api: Api) -> None:
    response = await api.client.get("/api/v1/stats/leaders", params={"metric": "height"})

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "UNKNOWN_METRIC"


async def test_stats_leaders_validation(api: Api) -> None:
    response = await api.client.get("/api/v1/stats/leaders")
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"

    for limit in (0, 200):
        response = await api.client.get(
            "/api/v1/stats/leaders", params={"metric": "goals", "limit": limit}
        )
        assert response.status_code == 422
