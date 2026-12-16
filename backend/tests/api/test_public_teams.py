"""Публичное API команд (ТЗ, раздел 5, п. 7, раздел 10; задача 3.4)."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.models import MatchEvent, MatchLineup
from app.models.enums import EventType, LeftVia, MatchStatus, TournamentStatus, TournamentType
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


async def test_list_teams_search_and_pagination(api: Api) -> None:
    session = api.session
    await make_team(session, name="Альфа")
    await make_team(session, name="Бета")
    await make_team(session, name="Гамма")

    response = await api.client.get("/api/v1/teams")

    assert response.status_code == 200
    body = response.json()
    assert (body["total"], body["limit"], body["offset"]) == (3, 20, 0)
    assert [item["name"] for item in body["items"]] == ["Альфа", "Бета", "Гамма"]
    assert body["items"][0] == {
        "id": body["items"][0]["id"],
        "name": "Альфа",
        "short_name": body["items"][0]["short_name"],
        "logo_url": None,
    }

    response = await api.client.get("/api/v1/teams", params={"search": "бет"})
    assert [item["name"] for item in response.json()["items"]] == ["Бета"]

    response = await api.client.get("/api/v1/teams", params={"limit": 1, "offset": 1})
    body = response.json()
    assert body["total"] == 3 and [item["name"] for item in body["items"]] == ["Бета"]


async def test_team_detail(api: Api) -> None:
    session = api.session
    season = await make_season(session, is_current=True)
    division = await make_division(session, level=1)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, division=division, teams=[home, away])
    league.status = TournamentStatus.FINISHED
    await make_match(session, league, home, away, home_score=3, away_score=0)
    captain = await make_player(session)
    home.captain_player_id = captain.id
    home.photo_url = "media/teams/home.jpg"
    await session.flush()

    response = await api.client.get(f"/api/v1/teams/{home.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == home.name and body["short_name"] == home.short_name
    assert body["photo_url"] == "media/teams/home.jpg"
    assert body["captain"] == {
        "id": captain.id,
        "last_name": captain.last_name,
        "first_name": captain.first_name,
        "middle_name": None,
    }
    assert body["division"] == {"id": division.id, "name": division.name, "level": 1}
    assert body["trophies"] == [
        {
            "tournament_id": league.id,
            "name": league.name,
            "type": "league",
            "season_id": season.id,
            "season_name": season.name,
            "place": 1,
        }
    ]


async def test_team_not_found(api: Api) -> None:
    response = await api.client.get("/api/v1/teams/999999")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "TEAM_NOT_FOUND"


async def test_team_squad_current_season_by_default(api: Api) -> None:
    session = api.session
    season = await make_season(
        session, start_date=date(2026, 2, 1), end_date=date(2026, 6, 30), is_current=True
    )
    team = await make_team(session)
    keeper = await make_player(session, last_name="Вратарь")
    field_player = await make_player(session, last_name="Полевой")
    left = await make_player(session, last_name="Ушедший")
    keeper_membership = await make_membership(session, keeper, team, season)
    keeper_membership.shirt_number = 1
    field_membership = await make_membership(session, field_player, team, season)
    field_membership.shirt_number = 10
    await make_membership(
        session, left, team, season, joined_on=date(2026, 2, 1), left_on=date(2026, 3, 1),
        left_via=LeftVia.RELEASE,
    )  # fmt: skip
    await session.flush()

    response = await api.client.get(f"/api/v1/teams/{team.id}/squad")

    assert response.status_code == 200
    body = response.json()
    assert body["season"]["id"] == season.id and body["season"]["is_current"] is True
    players = {item["player"]["id"]: item for item in body["players"]}
    assert set(players) == {keeper.id, field_player.id}
    assert players[keeper.id]["shirt_number"] == 1
    assert players[field_player.id]["shirt_number"] == 10


async def test_team_squad_past_season(api: Api) -> None:
    session = api.session
    current = await make_season(
        session, start_date=date(2026, 2, 1), end_date=date(2026, 6, 30), is_current=True
    )
    past = await make_season(
        session, start_date=date(2025, 9, 1), end_date=date(2025, 12, 30)
    )
    team = await make_team(session)
    player = await make_player(session)
    await make_membership(
        session, player, team, past, joined_on=date(2025, 9, 1), left_on=date(2025, 12, 30),
        left_via=LeftVia.SEASON_END,
    )  # fmt: skip

    response = await api.client.get(f"/api/v1/teams/{team.id}/squad", params={"season": past.id})

    assert response.status_code == 200
    body = response.json()
    assert body["season"]["id"] == past.id and body["season"]["is_current"] is False
    assert [item["player"]["id"] for item in body["players"]] == [player.id]
    assert body["players"][0]["shirt_number"] is None


async def test_team_squad_errors(api: Api) -> None:
    session = api.session
    team = await make_team(session)

    response = await api.client.get(f"/api/v1/teams/{team.id}/squad")
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "NO_CURRENT_SEASON"

    response = await api.client.get(f"/api/v1/teams/{team.id}/squad", params={"season": 999999})
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "SEASON_NOT_FOUND"


async def test_team_matches_recent_and_upcoming(api: Api) -> None:
    session = api.session
    season = await make_season(session, is_current=True)
    division = await make_division(session, level=1)
    team, other, third = await make_team(session), await make_team(session), await make_team(session)
    league = await make_tournament(
        session, season, division=division, teams=[team, other, third]
    )
    # Сыгранный матч в прошлом и назначенный в будущем относительно реального «сейчас»
    played_at = datetime.now(tz=TZ) - timedelta(days=7)
    upcoming_at = datetime.now(tz=TZ) + timedelta(days=7)
    played = await make_match(
        session, league, team, other, home_score=2, away_score=1, scheduled_at=played_at
    )
    upcoming = await make_match(
        session, league, other, team, status=MatchStatus.SCHEDULED, scheduled_at=upcoming_at
    )
    await make_match(
        session, league, other, third, status=MatchStatus.SCHEDULED, scheduled_at=upcoming_at
    )

    response = await api.client.get(f"/api/v1/teams/{team.id}/matches", params={"limit": 5})

    assert response.status_code == 200
    body = response.json()
    assert [item["id"] for item in body["recent"]] == [played.id]
    assert [item["id"] for item in body["upcoming"]] == [upcoming.id]
    assert body["recent"][0]["home_team"]["id"] == team.id
    assert body["upcoming"][0]["away_team"]["id"] == team.id


async def test_team_matches_invalid_limit(api: Api) -> None:
    session = api.session
    team = await make_team(session)

    response = await api.client.get(f"/api/v1/teams/{team.id}/matches", params={"limit": 0})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"


async def test_team_tournament_stats(api: Api) -> None:
    """Статистика команды в турнире: строка таблицы и бомбардиры с ассистентами (4.1)."""
    session = api.session
    season = await make_season(session, is_current=True)
    division = await make_division(session, level=1)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, division=division, teams=[home, away])
    keeper = await make_player(session, last_name="Вратарь")
    scorer = await make_player(session, last_name="Бомбардир")
    assistant = await make_player(session, last_name="Ассистент")
    rival = await make_player(session, last_name="Соперник")
    match = await make_match(session, league, home, away, home_score=1, away_score=0)
    session.add_all(
        [
            MatchLineup(
                match_id=match.id, player_id=keeper.id, team_id=home.id, is_goalkeeper=True
            ),
            MatchLineup(match_id=match.id, player_id=scorer.id, team_id=home.id),
            MatchLineup(match_id=match.id, player_id=assistant.id, team_id=home.id),
            MatchLineup(
                match_id=match.id, player_id=rival.id, team_id=away.id, is_goalkeeper=True
            ),
            MatchEvent(
                match_id=match.id,
                team_id=home.id,
                type=EventType.GOAL,
                player_id=scorer.id,
                assist_player_id=assistant.id,
            ),
        ]
    )
    await session.flush()

    response = await api.client.get(f"/api/v1/teams/{home.id}/tournaments/{league.id}/stats")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["team"]["id"] == home.id
    assert body["tournament"] == {"id": league.id, "name": league.name, "type": "league"}
    assert body["standing"]["position"] == 1
    assert body["standing"]["team"]["id"] == home.id
    assert (body["standing"]["points"], body["standing"]["goals_for"]) == (3, 1)
    assert [item["player"]["id"] for item in body["top_scorers"]] == [scorer.id]
    assert (body["top_scorers"][0]["value"], body["top_scorers"][0]["games"]) == (1, 1)
    assert [item["player"]["id"] for item in body["top_assists"]] == [assistant.id]
    assert body["top_assists"][0]["value"] == 1
    # игрок чужой команды в лидеры команды не попадает
    assert all(item["player"]["id"] != rival.id for item in body["top_scorers"])


async def test_team_tournament_stats_without_standing(api: Api) -> None:
    """У кубка строки таблицы нет: `standing = null`, лидеры пусты без сыгранных матчей (4.1)."""
    session = api.session
    season = await make_season(session, is_current=True)
    home, away = await make_team(session), await make_team(session)
    cup = await make_tournament(session, season, type=TournamentType.CUP, teams=[home, away])

    response = await api.client.get(f"/api/v1/teams/{home.id}/tournaments/{cup.id}/stats")

    assert response.status_code == 200
    body = response.json()
    assert body["tournament"]["type"] == "cup"
    assert body["standing"] is None
    assert body["top_scorers"] == [] and body["top_assists"] == []


async def test_team_tournament_stats_not_found(api: Api) -> None:
    """Нет команды или турнира — 404 в едином формате (4.1)."""
    session = api.session
    season = await make_season(session)
    team = await make_team(session)
    league = await make_tournament(session, season)

    missing_team = await api.client.get(f"/api/v1/teams/999999/tournaments/{league.id}/stats")
    assert missing_team.status_code == 404
    assert missing_team.json()["detail"]["code"] == "TEAM_NOT_FOUND"

    missing_tournament = await api.client.get(
        f"/api/v1/teams/{team.id}/tournaments/999999/stats"
    )
    assert missing_tournament.status_code == 404
    assert missing_tournament.json()["detail"]["code"] == "TOURNAMENT_NOT_FOUND"

