"""Панель админа: сезоны и трансферные окна (ТЗ, 3.1, 6.2, 6.7; задача 4.3)."""

from datetime import date

from httpx import AsyncClient
from sqlalchemy import select

from app.models import SquadMembership, TransferWindow
from app.models.enums import JoinedVia, SeasonHalf, UserRole
from tests.conftest import Api
from tests.factories import (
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


async def test_seasons_require_admin(api: Api) -> None:
    assert (await api.client.get("/api/v1/admin/seasons")).status_code == 401

    await make_user(api.session, login="ref", password=PASSWORD, role=UserRole.REFEREE)
    header = await _login(api.client, "ref", PASSWORD)
    response = await api.client.get("/api/v1/admin/seasons", headers={"Authorization": header})

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN"


async def test_create_season_and_list(api: Api) -> None:
    header = await _admin(api)

    response = await api.client.post(
        "/api/v1/admin/seasons",
        headers={"Authorization": header},
        json={
            "year": 2026,
            "half": "spring",
            "start_date": "2026-02-01",
            "end_date": "2026-06-30",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Весна 2026"
    assert body["is_current"] is False
    assert (body["start_date"], body["end_date"]) == ("2026-02-01", "2026-06-30")

    listed = await api.client.get("/api/v1/admin/seasons", headers={"Authorization": header})
    assert [item["id"] for item in listed.json()["items"]] == [body["id"]]


async def test_create_duplicate_season(api: Api) -> None:
    header = await _admin(api)
    payload = {
        "year": 2026,
        "half": "spring",
        "start_date": "2026-02-01",
        "end_date": "2026-06-30",
    }
    await api.client.post("/api/v1/admin/seasons", headers={"Authorization": header}, json=payload)

    response = await api.client.post(
        "/api/v1/admin/seasons", headers={"Authorization": header}, json=payload
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "SEASON_EXISTS"


async def test_create_season_invalid_dates(api: Api) -> None:
    header = await _admin(api)

    response = await api.client.post(
        "/api/v1/admin/seasons",
        headers={"Authorization": header},
        json={
            "year": 2026,
            "half": "spring",
            "start_date": "2026-06-30",
            "end_date": "2026-02-01",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"


async def test_update_season(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session, year=2026, half=SeasonHalf.SPRING)

    response = await api.client.patch(
        f"/api/v1/admin/seasons/{season.id}",
        headers={"Authorization": header},
        json={"name": "Особый сезон"},
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Особый сезон"


async def test_delete_empty_season(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session, year=2026)

    response = await api.client.delete(
        f"/api/v1/admin/seasons/{season.id}", headers={"Authorization": header}
    )

    assert response.status_code == 204
    listed = await api.client.get("/api/v1/admin/seasons", headers={"Authorization": header})
    assert listed.json()["total"] == 0


async def test_delete_non_empty_season(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session, year=2026)
    await make_tournament(api.session, season)

    response = await api.client.delete(
        f"/api/v1/admin/seasons/{season.id}", headers={"Authorization": header}
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "SEASON_NOT_EMPTY"


async def test_season_not_found(api: Api) -> None:
    header = await _admin(api)

    response = await api.client.patch(
        "/api/v1/admin/seasons/999999",
        headers={"Authorization": header},
        json={"name": "X"},
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "SEASON_NOT_FOUND"


async def test_open_season_carries_squad(api: Api) -> None:
    header = await _admin(api)
    previous = await make_season(
        api.session,
        year=2025,
        start_date=date(2025, 2, 1),
        end_date=date(2025, 6, 30),
    )
    current = await make_season(
        api.session,
        year=2026,
        start_date=date(2026, 2, 1),
        end_date=date(2026, 6, 30),
    )
    team = await make_team(api.session)
    player = await make_player(api.session)
    await make_membership(api.session, player, team, previous)

    response = await api.client.post(
        f"/api/v1/admin/seasons/{current.id}/open", headers={"Authorization": header}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["carried_over"] == 1
    assert body["season"]["is_current"] is True

    carried = await api.session.scalar(
        select(SquadMembership).where(SquadMembership.season_id == current.id)
    )
    assert carried is not None
    assert carried.joined_via == JoinedVia.CARRIED_OVER
    assert carried.team_id == team.id and carried.player_id == player.id


async def test_open_season_twice_conflict(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session, year=2026)
    await api.client.post(
        f"/api/v1/admin/seasons/{season.id}/open", headers={"Authorization": header}
    )

    response = await api.client.post(
        f"/api/v1/admin/seasons/{season.id}/open", headers={"Authorization": header}
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "SEASON_ALREADY_CURRENT"


async def test_windows_crud(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(
        api.session, year=2026, start_date=date(2026, 2, 1), end_date=date(2026, 6, 30)
    )

    created = await api.client.post(
        f"/api/v1/admin/seasons/{season.id}/windows",
        headers={"Authorization": header},
        json={"starts_on": "2026-03-01", "ends_on": "2026-03-15"},
    )
    assert created.status_code == 201
    window_id = created.json()["id"]
    assert created.json()["season_id"] == season.id

    listed = await api.client.get(
        f"/api/v1/admin/seasons/{season.id}/windows", headers={"Authorization": header}
    )
    assert [item["id"] for item in listed.json()] == [window_id]

    updated = await api.client.patch(
        f"/api/v1/admin/windows/{window_id}",
        headers={"Authorization": header},
        json={"ends_on": "2026-03-20"},
    )
    assert updated.status_code == 200
    assert updated.json()["ends_on"] == "2026-03-20"

    deleted = await api.client.delete(
        f"/api/v1/admin/windows/{window_id}", headers={"Authorization": header}
    )
    assert deleted.status_code == 204
    assert await api.session.get(TransferWindow, window_id) is None


async def test_window_outside_season(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(
        api.session, year=2026, start_date=date(2026, 2, 1), end_date=date(2026, 6, 30)
    )

    response = await api.client.post(
        f"/api/v1/admin/seasons/{season.id}/windows",
        headers={"Authorization": header},
        json={"starts_on": "2026-01-01", "ends_on": "2026-01-31"},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "WINDOW_OUTSIDE_SEASON"


async def test_windows_season_not_found(api: Api) -> None:
    header = await _admin(api)

    response = await api.client.get(
        "/api/v1/admin/seasons/999999/windows", headers={"Authorization": header}
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "SEASON_NOT_FOUND"
