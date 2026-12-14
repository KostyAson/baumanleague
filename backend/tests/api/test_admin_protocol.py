"""Панель админа: судьи и протокол матча (ТЗ, раздел 8; задача 4.8)."""

from datetime import date

from httpx import AsyncClient
from sqlalchemy import select

from app.models import AuditLog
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

PASSWORD = "admin-secret-1"


async def _login(client: AsyncClient, login: str, password: str) -> str:
    response = await client.post(
        "/api/v1/auth/login", json={"login": login, "password": password}
    )
    assert response.status_code == 200, response.text
    return f"Bearer {response.json()['access_token']}"


async def _admin(api: Api) -> str:
    await make_user(api.session, login="admin", password=PASSWORD, role=UserRole.ADMIN)
    return await _login(api.client, "admin", PASSWORD)


async def test_matches_endpoints_require_admin(api: Api) -> None:
    assert (await api.client.post("/api/v1/admin/matches", json={})).status_code == 401

    await make_user(api.session, login="ref", password=PASSWORD, role=UserRole.REFEREE)
    header = await _login(api.client, "ref", PASSWORD)
    response = await api.client.post(
        "/api/v1/admin/matches/1/reopen", headers={"Authorization": header}
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN"


async def _playable_match(api: Api):
    season = await make_season(api.session, is_current=True)
    tournament = await make_tournament(api.session, season)
    home, away = await make_team(api.session), await make_team(api.session)
    match = await make_match(api.session, tournament, home, away)
    home_gk, home_striker = await make_player(api.session), await make_player(api.session)
    away_gk, away_player = await make_player(api.session), await make_player(api.session)
    for player in (home_gk, home_striker):
        await make_membership(api.session, player, home, season, joined_on=date(2000, 1, 1))
    for player in (away_gk, away_player):
        await make_membership(api.session, player, away, season, joined_on=date(2000, 1, 1))
    return match, home, away, home_gk, home_striker, away_gk


async def test_protocol_lineups_events_result_and_close(api: Api) -> None:
    header = await _admin(api)
    match, home, away, home_gk, home_striker, away_gk = await _playable_match(api)

    home_lineup = await api.client.put(
        f"/api/v1/admin/matches/{match.id}/lineups/{home.id}",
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
        f"/api/v1/admin/matches/{match.id}/lineups/{away.id}",
        headers={"Authorization": header},
        json={
            "players": [
                {"player_id": away_gk.id, "is_goalkeeper": True},
            ]
        },
    )
    assert away_lineup.status_code == 200

    events = await api.client.put(
        f"/api/v1/admin/matches/{match.id}/events",
        headers={"Authorization": header},
        json={
            "events": [
                {"type": "goal", "player_id": home_striker.id, "minute": 12},
            ]
        },
    )
    assert events.status_code == 200

    result = await api.client.put(
        f"/api/v1/admin/matches/{match.id}/result",
        headers={"Authorization": header},
        json={"home_score": 1, "away_score": 0, "mvp_player_id": home_striker.id},
    )
    assert result.status_code == 200

    closed = await api.client.post(
        f"/api/v1/admin/matches/{match.id}/close",
        headers={"Authorization": header},
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "finished"
    assert closed.json()["protocol_status"] == "closed"
async def test_close_protocol_score_mismatch(api: Api) -> None:
    header = await _admin(api)
    match, _, _, _, _, _ = await _playable_match(api)
    await api.client.put(
        f"/api/v1/admin/matches/{match.id}/result",
        headers={"Authorization": header},
        json={"home_score": 2, "away_score": 0},
    )

    response = await api.client.post(
        f"/api/v1/admin/matches/{match.id}/close", headers={"Authorization": header}
    )

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "SCORE_MISMATCH"


async def test_technical_result_and_reopen(api: Api) -> None:
    header = await _admin(api)
    match, _, _, _, _, _ = await _playable_match(api)

    technical = await api.client.put(
        f"/api/v1/admin/matches/{match.id}/technical-result",
        headers={"Authorization": header},
        json={"technical_result": "home_win"},
    )
    assert technical.status_code == 200
    assert technical.json()["home_score"] == 5
    assert technical.json()["away_score"] == 0

    closed = await api.client.post(
        f"/api/v1/admin/matches/{match.id}/close", headers={"Authorization": header}
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "finished"

    reopened = await api.client.post(
        f"/api/v1/admin/matches/{match.id}/reopen", headers={"Authorization": header}
    )
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "scheduled"
    assert reopened.json()["protocol_status"] == "open"


async def test_set_referees_replaces_list(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session)
    tournament = await make_tournament(api.session, season)
    home, away = await make_team(api.session), await make_team(api.session)
    match = await make_match(api.session, tournament, home, away)
    first = await make_user(
        api.session, login="ref1", password=PASSWORD, role=UserRole.REFEREE,
        full_name="Судья Один",
    )
    second = await make_user(
        api.session, login="ref2", password=PASSWORD, role=UserRole.REFEREE,
        full_name="Судья Два",
    )

    assigned = await api.client.put(
        f"/api/v1/admin/matches/{match.id}/referees",
        headers={"Authorization": header},
        json={"referee_ids": [first.id]},
    )
    assert assigned.status_code == 200
    assert [item["id"] for item in assigned.json()["referees"]] == [first.id]

    replaced = await api.client.put(
        f"/api/v1/admin/matches/{match.id}/referees",
        headers={"Authorization": header},
        json={"referee_ids": [second.id]},
    )
    assert replaced.status_code == 200
    assert [item["id"] for item in replaced.json()["referees"]] == [second.id]

    cleared = await api.client.put(
        f"/api/v1/admin/matches/{match.id}/referees",
        headers={"Authorization": header},
        json={"referee_ids": []},
    )
    assert cleared.status_code == 200
    assert cleared.json()["referees"] == []

    captain_team = await make_team(api.session)
    captain = await make_user(
        api.session, login="cap", password=PASSWORD, role=UserRole.CAPTAIN, team=captain_team
    )
    invalid = await api.client.put(
        f"/api/v1/admin/matches/{match.id}/referees",
        headers={"Authorization": header},
        json={"referee_ids": [captain.id]},
    )
    assert invalid.status_code == 400
    assert invalid.json()["detail"]["code"] == "NOT_A_REFEREE"

