"""Публичное API матчей (ТЗ, разделы 3.7, 5 п. 4–5, 10; задача 3.3)."""

from datetime import datetime
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.models import MatchEvent, MatchLineup, MatchReferee
from app.models.enums import EventType, MatchStatus, UserRole
from tests.conftest import Api
from tests.factories import (
    make_division,
    make_match,
    make_player,
    make_season,
    make_team,
    make_tournament,
    make_user,
    make_venue,
)

TZ = ZoneInfo(settings.timezone)


def at(day: int, hour: int = 12) -> datetime:
    return datetime(2026, 3, day, hour, tzinfo=TZ)


class World:
    """Лига из трёх команд: один матч сыгран, один назначен, один перенесён."""

    def __init__(self, session) -> None:
        self.session = session

    async def build(self) -> "World":
        s = self.session
        self.season = await make_season(s, is_current=True)
        self.division = await make_division(s, level=1)
        self.a, self.b, self.c = [await make_team(s) for _ in range(3)]
        self.league = await make_tournament(
            s, self.season, division=self.division, teams=[self.a, self.b, self.c]
        )
        self.finished = await make_match(
            s, self.league, self.a, self.b, round=1, home_score=2, away_score=1, scheduled_at=at(1)
        )
        self.scheduled = await make_match(
            s, self.league, self.a, self.c, round=2, status=MatchStatus.SCHEDULED, scheduled_at=at(8, 14)
        )  # fmt: skip
        self.postponed = await make_match(
            s, self.league, self.b, self.c, round=2, status=MatchStatus.POSTPONED, scheduled_at=at(8, 16)
        )  # fmt: skip
        return self


async def test_list_matches_sorted_and_pagination(api: Api) -> None:
    world = await World(api.session).build()

    response = await api.client.get("/api/v1/matches")

    assert response.status_code == 200
    body = response.json()
    assert (body["total"], body["limit"], body["offset"]) == (3, 20, 0)
    assert [item["id"] for item in body["items"]] == [
        world.finished.id,
        world.scheduled.id,
        world.postponed.id,
    ]
    first = body["items"][0]
    assert first["tournament"] == {
        "id": world.league.id,
        "name": world.league.name,
        "type": "league",
    }
    assert first["home_team"]["id"] == world.a.id
    assert (first["home_score"], first["away_score"]) == (2, 1)
    assert first["status"] == "finished"

    response = await api.client.get("/api/v1/matches", params={"limit": 1, "offset": 1})
    body = response.json()
    assert [item["id"] for item in body["items"]] == [world.scheduled.id]


async def test_list_matches_filters(api: Api) -> None:
    world = await World(api.session).build()

    response = await api.client.get(
        "/api/v1/matches", params={"tournament": world.league.id, "round": 2}
    )
    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [
        world.scheduled.id,
        world.postponed.id,
    ]

    response = await api.client.get("/api/v1/matches", params={"team": world.a.id})
    assert [item["id"] for item in response.json()["items"]] == [
        world.finished.id,
        world.scheduled.id,
    ]

    response = await api.client.get(
        "/api/v1/matches", params={"status": "postponed"}
    )
    assert [item["id"] for item in response.json()["items"]] == [world.postponed.id]

    response = await api.client.get(
        "/api/v1/matches", params={"date_from": "2026-03-08", "date_to": "2026-03-08"}
    )
    assert [item["id"] for item in response.json()["items"]] == [
        world.scheduled.id,
        world.postponed.id,
    ]


async def test_list_matches_season_filter(api: Api) -> None:
    world = await World(api.session).build()
    other_season = await make_season(api.session)
    other_a, other_b = await make_team(api.session), await make_team(api.session)
    other_league = await make_tournament(api.session, other_season, teams=[other_a, other_b])
    other_match = await make_match(
        api.session, other_league, other_a, other_b, home_score=1, away_score=0, scheduled_at=at(2)
    )

    response = await api.client.get("/api/v1/matches", params={"season": world.season.id})
    assert [item["id"] for item in response.json()["items"]] == [
        world.finished.id,
        world.scheduled.id,
        world.postponed.id,
    ]

    response = await api.client.get("/api/v1/matches", params={"season": other_season.id})
    assert [item["id"] for item in response.json()["items"]] == [other_match.id]


async def test_list_matches_validation(api: Api) -> None:
    response = await api.client.get("/api/v1/matches", params={"status": "unknown"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"

    for limit in (0, 200):
        response = await api.client.get("/api/v1/matches", params={"limit": limit})
        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "VALIDATION_ERROR"


async def test_match_detail(api: Api) -> None:
    session = api.session
    season = await make_season(session, is_current=True)
    division = await make_division(session, level=1)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, division=division, teams=[home, away])
    venue = await make_venue(session, name="Поле 1", address="Москва")
    referee = await make_user(session, role=UserRole.REFEREE)
    scorer = await make_player(session, last_name="Голев")
    assistant = await make_player(session, last_name="Пасов")
    goalkeeper = await make_player(session, last_name="Вратарь")
    mvp = await make_player(session, last_name="Лучший")
    match = await make_match(session, league, home, away, home_score=1, away_score=0)
    match.venue_id = venue.id
    match.mvp_player_id = mvp.id
    session.add_all(
        [
            MatchLineup(match_id=match.id, player_id=scorer.id, team_id=home.id, shirt_number=9),
            MatchLineup(
                match_id=match.id, player_id=goalkeeper.id, team_id=away.id, is_goalkeeper=True
            ),
            MatchReferee(match_id=match.id, user_id=referee.id),
            MatchEvent(
                match_id=match.id,
                team_id=home.id,
                type=EventType.GOAL,
                player_id=scorer.id,
                assist_player_id=assistant.id,
                minute=12,
            ),
        ]
    )
    await session.flush()

    response = await api.client.get(f"/api/v1/matches/{match.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["tournament"]["id"] == league.id
    assert body["home_team"]["id"] == home.id and body["away_team"]["id"] == away.id
    assert (body["home_score"], body["away_score"]) == (1, 0)
    assert body["protocol_status"] == "closed"
    assert body["venue"] == {"id": venue.id, "name": "Поле 1", "address": "Москва"}
    assert body["mvp"]["id"] == mvp.id
    assert body["referees"] == [{"id": referee.id, "full_name": None}]
    assert body["referee_name"] is None

    lineups = {item["team"]["id"]: item["players"] for item in body["lineups"]}
    assert set(lineups) == {home.id, away.id}
    home_player = next(player for player in lineups[home.id] if player["player"]["id"] == scorer.id)
    assert (home_player["shirt_number"], home_player["is_goalkeeper"]) == (9, False)
    away_player = lineups[away.id][0]
    assert away_player["is_goalkeeper"] is True

    assert len(body["events"]) == 1
    event = body["events"][0]
    assert event["type"] == "goal" and event["minute"] == 12
    assert event["player"]["id"] == scorer.id
    assert event["assist"]["id"] == assistant.id
    assert event["team"]["id"] == home.id


async def test_match_detail_archive_referee(api: Api) -> None:
    session = api.session
    season = await make_season(session)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, teams=[home, away])
    match = await make_match(
        session, league, home, away, home_score=0, away_score=0, referee_name="Иванов Иван"
    )

    response = await api.client.get(f"/api/v1/matches/{match.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["referee_name"] == "Иванов Иван"
    assert body["referees"] == []
    assert body["lineups"] == [] and body["events"] == []


async def test_match_not_found(api: Api) -> None:
    response = await api.client.get("/api/v1/matches/999999")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "MATCH_NOT_FOUND"


async def test_list_matches_order(api: Api) -> None:
    """Порядок по дате: `order` задаёт направление, матч без даты — всегда в конце (4.4)."""
    world = await World(api.session).build()
    undated = await make_match(
        api.session, world.league, world.b, world.a, round=3, status=MatchStatus.SCHEDULED
    )

    ascending = await api.client.get("/api/v1/matches", params={"order": "asc"})
    assert ascending.status_code == 200
    assert [item["id"] for item in ascending.json()["items"]] == [
        world.finished.id,
        world.scheduled.id,
        world.postponed.id,
        undated.id,
    ]

    descending = await api.client.get("/api/v1/matches", params={"order": "desc"})
    assert descending.status_code == 200
    assert [item["id"] for item in descending.json()["items"]] == [
        world.postponed.id,
        world.scheduled.id,
        world.finished.id,
        undated.id,
    ]

    default_order = await api.client.get("/api/v1/matches")
    assert [item["id"] for item in default_order.json()["items"]] == [
        world.finished.id,
        world.scheduled.id,
        world.postponed.id,
        undated.id,
    ]

    invalid = await api.client.get("/api/v1/matches", params={"order": "sideways"})
    assert invalid.status_code == 422
    assert invalid.json()["detail"]["code"] == "VALIDATION_ERROR"

