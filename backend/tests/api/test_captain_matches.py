"""Панель капитана: матчи команды и состав на матч (ТЗ, 4.3, 8; задача 4.12)."""

from datetime import UTC, date, datetime, timedelta

from httpx import AsyncClient

from app.models.enums import ProtocolStatus, UserRole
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

PASSWORD = "captain-secret-1"


async def _login(client: AsyncClient, login: str, password: str) -> str:
    response = await client.post(
        "/api/v1/auth/login", json={"login": login, "password": password}
    )
    assert response.status_code == 200, response.text
    return f"Bearer {response.json()['access_token']}"


async def _captain(api: Api, team):
    await make_user(
        api.session, login="cap", password=PASSWORD, role=UserRole.CAPTAIN, team=team
    )
    return await _login(api.client, "cap", PASSWORD)


async def _playable(api: Api, *, scheduled_at=None):
    season = await make_season(api.session, is_current=True)
    tournament = await make_tournament(api.session, season)
    home, away = await make_team(api.session), await make_team(api.session)
    if scheduled_at is None:
        scheduled_at = datetime.now(UTC) + timedelta(days=1)
    match = await make_match(api.session, tournament, home, away, scheduled_at=scheduled_at)
    home_gk, home_player = await make_player(api.session), await make_player(api.session)
    for player in (home_gk, home_player):
        await make_membership(api.session, player, home, season, joined_on=date(2000, 1, 1))
    header = await _captain(api, home)
    return match, tournament, home, away, home_gk, home_player, header


async def test_captain_matches_require_captain(api: Api) -> None:
    assert (await api.client.get("/api/v1/captain/matches")).status_code == 401

    await make_user(api.session, login="admin", password=PASSWORD, role=UserRole.ADMIN)
    header = await _login(api.client, "admin", PASSWORD)
    response = await api.client.get(
        "/api/v1/captain/matches", headers={"Authorization": header}
    )
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN"


async def test_list_open_matches_only(api: Api) -> None:
    match, tournament, home, away, _gk, _player, header = await _playable(api)
    # Сыгранный матч (закрытый протокол) в список не попадает
    await make_match(api.session, tournament, home, away, round=2, home_score=1, away_score=0)

    response = await api.client.get(
        "/api/v1/captain/matches", headers={"Authorization": header}
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["id"] == match.id


async def test_get_lineup_available_and_locked(api: Api) -> None:
    match, _t, _home, _away, gk, player, header = await _playable(api)

    response = await api.client.get(
        f"/api/v1/captain/matches/{match.id}/lineup", headers={"Authorization": header}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["match_id"] == match.id
    assert body["locked"] is False
    assert body["lineup"] == []
    assert {item["player"]["id"] for item in body["available"]} == {gk.id, player.id}


async def test_set_lineup_and_goalkeeper_required(api: Api) -> None:
    match, _t, _home, _away, gk, player, header = await _playable(api)

    ok = await api.client.put(
        f"/api/v1/captain/matches/{match.id}/lineup",
        headers={"Authorization": header},
        json={
            "players": [
                {"player_id": gk.id, "is_goalkeeper": True},
                {"player_id": player.id, "shirt_number": 9},
            ]
        },
    )
    assert ok.status_code == 200, ok.text
    assert len(ok.json()["lineup"]) == 2

    bad = await api.client.put(
        f"/api/v1/captain/matches/{match.id}/lineup",
        headers={"Authorization": header},
        json={
            "players": [
                {"player_id": gk.id, "is_goalkeeper": True},
                {"player_id": player.id, "is_goalkeeper": True},
            ]
        },
    )
    assert bad.status_code == 400
    assert bad.json()["detail"]["code"] == "GOALKEEPER_REQUIRED"


async def test_lineup_editable_after_match_start_until_protocol_closed(api: Api) -> None:
    """После начала матча состав меняется, пока протокол открыт (ТЗ, раздел 14 п. 8)."""
    past = datetime.now(UTC) - timedelta(days=1)
    match, _t, _home, _away, gk, player, header = await _playable(api, scheduled_at=past)

    info = await api.client.get(
        f"/api/v1/captain/matches/{match.id}/lineup", headers={"Authorization": header}
    )
    assert info.status_code == 200
    assert info.json()["locked"] is False

    response = await api.client.put(
        f"/api/v1/captain/matches/{match.id}/lineup",
        headers={"Authorization": header},
        json={
            "players": [
                {"player_id": gk.id, "is_goalkeeper": True},
                {"player_id": player.id, "shirt_number": 9},
            ]
        },
    )
    assert response.status_code == 200, response.text
    assert len(response.json()["lineup"]) == 2


async def test_lineup_locked_when_protocol_closed(api: Api) -> None:
    match, _t, _home, _away, gk, _player, header = await _playable(api)
    match.protocol_status = ProtocolStatus.CLOSED
    await api.session.flush()

    info = await api.client.get(
        f"/api/v1/captain/matches/{match.id}/lineup", headers={"Authorization": header}
    )
    assert info.status_code == 200
    assert info.json()["locked"] is True

    response = await api.client.put(
        f"/api/v1/captain/matches/{match.id}/lineup",
        headers={"Authorization": header},
        json={"players": [{"player_id": gk.id, "is_goalkeeper": True}]},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "PROTOCOL_CLOSED"


async def test_lineup_team_not_in_match(api: Api) -> None:
    match, tournament, _home, away, _gk, _player, header = await _playable(api)
    other = await make_team(api.session)
    foreign = await make_match(
        api.session, tournament, away, other, round=2,
        scheduled_at=datetime.now(UTC) + timedelta(days=2),
    )

    response = await api.client.put(
        f"/api/v1/captain/matches/{foreign.id}/lineup",
        headers={"Authorization": header},
        json={"players": []},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "TEAM_NOT_IN_MATCH"


async def test_lineup_closed_protocol(api: Api) -> None:
    season = await make_season(api.session, is_current=True)
    tournament = await make_tournament(api.session, season)
    home, away = await make_team(api.session), await make_team(api.session)
    match = await make_match(api.session, tournament, home, away, home_score=1, away_score=0)
    header = await _captain(api, home)

    response = await api.client.put(
        f"/api/v1/captain/matches/{match.id}/lineup",
        headers={"Authorization": header},
        json={"players": []},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "PROTOCOL_CLOSED"
