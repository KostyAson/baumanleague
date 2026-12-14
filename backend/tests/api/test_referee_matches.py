"""Панель судьи: протокол назначенного матча (ТЗ, 4.3, 8; задача 4.11)."""

from datetime import UTC, date, datetime, timedelta

from httpx import AsyncClient

from app.models import MatchReferee, Tournament
from app.models.enums import UserRole
from tests.conftest import Api
from tests.factories import (
    make_match,
    make_membership,
    make_player,
    make_season,
    make_team,
    make_tournament,
    make_user,
)

PASSWORD = "referee-secret-1"


async def _login(client: AsyncClient, login: str, password: str) -> str:
    response = await client.post(
        "/api/v1/auth/login", json={"login": login, "password": password}
    )
    assert response.status_code == 200, response.text
    return f"Bearer {response.json()['access_token']}"


async def _referee(api: Api, *, login: str = "ref"):
    user = await make_user(
        api.session, login=login, password=PASSWORD, role=UserRole.REFEREE
    )
    header = await _login(api.client, login, PASSWORD)
    return user, header


async def _assigned_match(api: Api, *, referee, scheduled_at=None):
    season = await make_season(api.session, is_current=True)
    tournament = await make_tournament(api.session, season)
    home, away = await make_team(api.session), await make_team(api.session)
    if scheduled_at is None:
        scheduled_at = datetime.now(UTC) + timedelta(days=1)
    match = await make_match(api.session, tournament, home, away, scheduled_at=scheduled_at)
    home_gk, home_striker = await make_player(api.session), await make_player(api.session)
    away_gk, away_player = await make_player(api.session), await make_player(api.session)
    for player in (home_gk, home_striker):
        await make_membership(api.session, player, home, season, joined_on=date(2000, 1, 1))
    for player in (away_gk, away_player):
        await make_membership(api.session, player, away, season, joined_on=date(2000, 1, 1))
    api.session.add(MatchReferee(match_id=match.id, user_id=referee.id))
    await api.session.flush()
    return match, home, away, home_gk, home_striker, away_gk


async def test_referee_endpoints_require_referee(api: Api) -> None:
    assert (await api.client.get("/api/v1/referee/matches")).status_code == 401

    team = await make_team(api.session)
    await make_user(
        api.session, login="cap", password=PASSWORD, role=UserRole.CAPTAIN, team=team
    )
    header = await _login(api.client, "cap", PASSWORD)
    response = await api.client.get(
        "/api/v1/referee/matches", headers={"Authorization": header}
    )
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN"


async def test_list_only_assigned_matches(api: Api) -> None:
    referee, header = await _referee(api)
    match, *_ = await _assigned_match(api, referee=referee)
    # Второй матч судье не назначен
    tournament = await api.session.get(Tournament, match.tournament_id)
    await make_match(
        api.session, tournament, await make_team(api.session), await make_team(api.session),
        round=2,
    )

    response = await api.client.get(
        "/api/v1/referee/matches", headers={"Authorization": header}
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["id"] == match.id


async def test_not_assigned_referee_forbidden(api: Api) -> None:
    referee, header = await _referee(api)
    match, *_ = await _assigned_match(api, referee=referee)

    other, other_header = await _referee(api, login="ref2")
    response = await api.client.get(
        f"/api/v1/referee/matches/{match.id}", headers={"Authorization": other_header}
    )
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "NOT_ASSIGNED_REFEREE"


async def test_match_detail_includes_both_squads(api: Api) -> None:
    referee, header = await _referee(api)
    match, home, away, home_gk, home_striker, away_gk = await _assigned_match(
        api, referee=referee
    )

    response = await api.client.get(
        f"/api/v1/referee/matches/{match.id}", headers={"Authorization": header}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == match.id
    squads = {item["team"]["id"]: item for item in body["squads"]}
    assert set(squads) == {home.id, away.id}
    assert {p["player"]["id"] for p in squads[home.id]["players"]} == {home_gk.id, home_striker.id}


async def test_full_protocol_flow_and_closed(api: Api) -> None:
    referee, header = await _referee(api)
    match, home, away, home_gk, home_striker, away_gk = await _assigned_match(
        api, referee=referee
    )

    home_lineup = await api.client.put(
        f"/api/v1/referee/matches/{match.id}/lineups/{home.id}",
        headers={"Authorization": header},
        json={
            "players": [
                {"player_id": home_gk.id, "is_goalkeeper": True},
                {"player_id": home_striker.id, "shirt_number": 9},
            ]
        },
    )
    assert home_lineup.status_code == 200, home_lineup.text
    away_lineup = await api.client.put(
        f"/api/v1/referee/matches/{match.id}/lineups/{away.id}",
        headers={"Authorization": header},
        json={"players": [{"player_id": away_gk.id, "is_goalkeeper": True}]},
    )
    assert away_lineup.status_code == 200

    events = await api.client.put(
        f"/api/v1/referee/matches/{match.id}/events",
        headers={"Authorization": header},
        json={"events": [{"type": "goal", "player_id": home_striker.id, "minute": 12}]},
    )
    assert events.status_code == 200

    result = await api.client.put(
        f"/api/v1/referee/matches/{match.id}/result",
        headers={"Authorization": header},
        json={"home_score": 1, "away_score": 0, "mvp_player_id": home_striker.id},
    )
    assert result.status_code == 200

    closed = await api.client.post(
        f"/api/v1/referee/matches/{match.id}/close", headers={"Authorization": header}
    )
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "finished"
    assert closed.json()["protocol_status"] == "closed"

    again = await api.client.put(
        f"/api/v1/referee/matches/{match.id}/events",
        headers={"Authorization": header},
        json={"events": []},
    )
    assert again.status_code == 400
    assert again.json()["detail"]["code"] == "PROTOCOL_CLOSED"


async def test_referee_sets_technical_result(api: Api) -> None:
    referee, header = await _referee(api)
    match, *_ = await _assigned_match(api, referee=referee)

    technical = await api.client.put(
        f"/api/v1/referee/matches/{match.id}/technical-result",
        headers={"Authorization": header},
        json={"technical_result": "away_win"},
    )
    assert technical.status_code == 200
    assert technical.json()["home_score"] == 0
    assert technical.json()["away_score"] == 5

    closed = await api.client.post(
        f"/api/v1/referee/matches/{match.id}/close", headers={"Authorization": header}
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "finished"
