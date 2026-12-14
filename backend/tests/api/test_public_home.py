"""Публичное API главной страницы (ТЗ, раздел 5, п. 1, 10; задача 3.6)."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.models.enums import MatchStatus
from tests.conftest import Api
from tests.factories import (
    make_division,
    make_match,
    make_season,
    make_team,
    make_tournament,
)

TZ = ZoneInfo(settings.timezone)


async def test_home_current_season_data(api: Api) -> None:
    session = api.session
    season = await make_season(session, is_current=True)
    division = await make_division(session, level=1)
    home, away, third = await make_team(session), await make_team(session), await make_team(session)
    league = await make_tournament(session, season, division=division, teams=[home, away, third])
    played_at = datetime.now(tz=TZ) - timedelta(days=7)
    upcoming_at = datetime.now(tz=TZ) + timedelta(days=7)
    played = await make_match(
        session, league, home, away, home_score=2, away_score=1, scheduled_at=played_at
    )
    upcoming = await make_match(
        session, league, away, third, status=MatchStatus.SCHEDULED, scheduled_at=upcoming_at
    )

    response = await api.client.get("/api/v1/home")

    assert response.status_code == 200
    body = response.json()
    assert body["season"]["id"] == season.id and body["season"]["is_current"] is True
    assert [item["id"] for item in body["recent"]] == [played.id]
    assert [item["id"] for item in body["upcoming"]] == [upcoming.id]

    assert len(body["standings"]) == 1
    table = body["standings"][0]
    assert table["tournament"]["id"] == league.id
    assert table["division"] == {"id": division.id, "name": division.name, "level": 1}
    positions = [row["team"]["id"] for row in table["standings"]]
    assert positions[0] == home.id
    assert set(positions) == {home.id, away.id, third.id}
    assert table["standings"][0]["points"] == 3
    assert table["standings"][0]["form"] == ["W"]


async def test_home_standings_limited_to_top_five(api: Api) -> None:
    session = api.session
    season = await make_season(session, is_current=True)
    division = await make_division(session, level=1)
    teams = [await make_team(session) for _ in range(7)]
    await make_tournament(session, season, division=division, teams=teams)

    response = await api.client.get("/api/v1/home")

    assert response.status_code == 200
    standings = response.json()["standings"][0]["standings"]
    assert len(standings) == 5


async def test_home_without_current_season_uses_latest(api: Api) -> None:
    session = api.session
    await make_season(session, year=2024, start_date=date(2024, 2, 1), end_date=date(2024, 6, 30))
    latest = await make_season(
        session, year=2025, start_date=date(2025, 2, 1), end_date=date(2025, 6, 30)
    )

    response = await api.client.get("/api/v1/home")

    assert response.status_code == 200
    body = response.json()
    assert body["season"]["id"] == latest.id
    assert body["recent"] == [] and body["upcoming"] == [] and body["standings"] == []


async def test_home_without_any_season(api: Api) -> None:
    response = await api.client.get("/api/v1/home")

    assert response.status_code == 200
    assert response.json() == {
        "season": None,
        "upcoming": [],
        "recent": [],
        "standings": [],
    }
