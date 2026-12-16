"""Публичное API игроков (ТЗ, раздел 5, п. 8, 6.6, 10; задача 3.5)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.models import MatchEvent, MatchLineup
from app.models.enums import (
    EventType,
    JoinedVia,
    LeftVia,
    TournamentStatus,
)
from tests.conftest import Api
from tests.factories import (
    make_division,
    make_match,
    make_membership,
    make_player,
    make_season,
    make_team,
    make_tournament,
)

TZ = ZoneInfo(settings.timezone)


def at(day: int, hour: int = 12) -> datetime:
    return datetime(2026, 3, day, hour, tzinfo=TZ)


async def test_list_players_search_free_agent_and_pagination(api: Api) -> None:
    session = api.session
    season = await make_season(session, is_current=True)
    team = await make_team(session)
    free = await make_player(session, last_name="Свободный", first_name="Пётр")
    occupied = await make_player(session, last_name="Занятый")
    await make_membership(session, occupied, team, season, joined_on=season.start_date)

    response = await api.client.get("/api/v1/players")

    assert response.status_code == 200
    body = response.json()
    assert (body["total"], body["limit"], body["offset"]) == (2, 20, 0)
    assert body["items"][0] == {
        "id": occupied.id,
        "last_name": "Занятый",
        "first_name": "Иван",
        "middle_name": None,
        "photo_url": None,
        "birth_date": None,
    }
    assert "is_legionnaire" not in body["items"][0]

    response = await api.client.get("/api/v1/players", params={"free_agent": True})
    assert [item["id"] for item in response.json()["items"]] == [free.id]

    response = await api.client.get("/api/v1/players", params={"search": "свобод", "limit": 1})
    body = response.json()
    assert body["total"] == 1 and [item["id"] for item in body["items"]] == [free.id]


async def test_player_detail_with_team_titles_and_awards(api: Api) -> None:
    session = api.session
    season = await make_season(session, is_current=True)
    division = await make_division(session, level=1)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, division=division, teams=[home, away])
    league.status = TournamentStatus.FINISHED
    match = await make_match(session, league, home, away, home_score=3, away_score=0)
    player = await make_player(session, last_name="Капитан", is_legionnaire=True)
    await make_membership(session, player, home, season, joined_on=season.start_date)
    session.add(MatchLineup(match_id=match.id, player_id=player.id, team_id=home.id))
    session.add(
        MatchEvent(match_id=match.id, team_id=home.id, type=EventType.GOAL, player_id=player.id)
    )
    home.captain_player_id = player.id
    await session.flush()

    response = await api.client.get(f"/api/v1/players/{player.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["team"] == {"id": home.id, "name": home.name, "short_name": home.short_name}
    assert body["captain_of"] == {"id": home.id, "name": home.name, "short_name": home.short_name}
    assert body["birth_date"] is None
    assert body["is_legionnaire"] is True
    assert body["titles"] == [
        {
            "tournament_id": league.id,
            "name": league.name,
            "type": "league",
            "season_id": season.id,
            "season_name": season.name,
            "place": 1,
        }
    ]
    assert {award["category"] for award in body["awards"]} == {"goals", "goal_contributions"}


async def test_player_detail_free_agent(api: Api) -> None:
    free = await make_player(api.session, last_name="Свободный")

    response = await api.client.get(f"/api/v1/players/{free.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["team"] is None and body["captain_of"] is None
    assert body["is_legionnaire"] is False
    assert body["titles"] == [] and body["awards"] == []


async def test_player_not_found(api: Api) -> None:
    response = await api.client.get("/api/v1/players/999999")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "PLAYER_NOT_FOUND"


async def test_player_stats(api: Api) -> None:
    session = api.session
    season = await make_season(session, is_current=True)
    division = await make_division(session, level=1)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, division=division, teams=[home, away])
    player = await make_player(session)
    match = await make_match(session, league, home, away, home_score=2, away_score=1)
    session.add(MatchLineup(match_id=match.id, player_id=player.id, team_id=home.id))
    session.add_all(
        [
            MatchEvent(
                match_id=match.id, team_id=home.id, type=EventType.GOAL, player_id=player.id
            ),
            MatchEvent(
                match_id=match.id, team_id=home.id, type=EventType.PENALTY_GOAL, player_id=player.id
            ),
        ]
    )
    await session.flush()

    response = await api.client.get(f"/api/v1/players/{player.id}/stats")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == {
        "games": 1,
        "goals": 2,
        "assists": 0,
        "goal_contributions": 2,
        "goals_per_game": 2.0,
        "yellow_cards": 0,
        "red_cards": 0,
        "mvp": 0,
        "conceded": 0,
        "clean_sheets": 0,
    }
    assert [item["tournament"]["id"] for item in body["by_tournament"]] == [league.id]
    assert [item["season"]["id"] for item in body["by_season"]] == [season.id]
    assert body["by_season"][0]["stats"]["goals"] == 2


async def test_player_stats_without_matches(api: Api) -> None:
    player = await make_player(api.session)

    response = await api.client.get(f"/api/v1/players/{player.id}/stats")

    assert response.status_code == 200
    body = response.json()
    assert body["total"]["games"] == 0
    assert body["by_season"] == [] and body["by_tournament"] == []


async def test_player_matches_pagination(api: Api) -> None:
    session = api.session
    season = await make_season(session, is_current=True)
    division = await make_division(session, level=1)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, division=division, teams=[home, away])
    player = await make_player(session)
    first = await make_match(
        session, league, home, away, home_score=1, away_score=0, scheduled_at=at(1)
    )
    second = await make_match(
        session, league, away, home, home_score=0, away_score=2, scheduled_at=at(8)
    )
    for match in (first, second):
        session.add(MatchLineup(match_id=match.id, player_id=player.id, team_id=home.id))
    await session.flush()

    response = await api.client.get(
        f"/api/v1/players/{player.id}/matches", params={"limit": 1, "offset": 1}
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["total"], body["limit"], body["offset"]) == (2, 1, 1)
    assert [item["id"] for item in body["items"]] == [first.id]

    # По умолчанию — 10 матчей на страницу
    response = await api.client.get(f"/api/v1/players/{player.id}/matches")
    assert response.json()["limit"] == 10


async def test_player_matches_invalid_limit(api: Api) -> None:
    player = await make_player(api.session)

    for limit in (0, 200):
        response = await api.client.get(
            f"/api/v1/players/{player.id}/matches", params={"limit": limit}
        )
        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "VALIDATION_ERROR"


async def test_player_history(api: Api) -> None:
    session = api.session
    season = await make_season(session, is_current=True)
    team_a, team_b = await make_team(session), await make_team(session)
    player = await make_player(session)
    first = await make_membership(
        session, player, team_a, season, joined_on=date(2026, 2, 1), left_on=date(2026, 3, 1),
        left_via=LeftVia.TRANSFER,
    )  # fmt: skip
    second = await make_membership(
        session, player, team_b, season, joined_on=date(2026, 3, 1), joined_via=JoinedVia.TRANSFER
    )
    second.previous_membership_id = first.id
    await session.flush()

    response = await api.client.get(f"/api/v1/players/{player.id}/history")

    assert response.status_code == 200
    body = response.json()
    assert [(event["date"], event["type"]) for event in body] == [
        ("2026-02-01", "joined"),
        ("2026-03-01", "transfer"),
    ]
    assert body[0]["from_team"] is None and body[0]["to_team"]["id"] == team_a.id
    assert body[1]["from_team"]["id"] == team_a.id and body[1]["to_team"]["id"] == team_b.id

