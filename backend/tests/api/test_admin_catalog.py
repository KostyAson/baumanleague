"""Панель админа: дивизионы и площадки (ТЗ, 3.3, 3.7; задача 4.3)."""

from httpx import AsyncClient

from app.models import Division, Venue
from app.models.enums import UserRole
from tests.conftest import Api
from tests.factories import (
    make_division,
    make_match,
    make_season,
    make_team,
    make_tournament,
    make_user,
    make_venue,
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


async def test_catalog_requires_admin(api: Api) -> None:
    assert (await api.client.get("/api/v1/admin/divisions")).status_code == 401
    assert (await api.client.get("/api/v1/admin/venues")).status_code == 401

    await make_user(api.session, login="ref", password=PASSWORD, role=UserRole.REFEREE)
    header = await _login(api.client, "ref", PASSWORD)
    response = await api.client.get("/api/v1/admin/divisions", headers={"Authorization": header})

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN"


async def test_divisions_crud(api: Api) -> None:
    header = await _admin(api)

    created = await api.client.post(
        "/api/v1/admin/divisions",
        headers={"Authorization": header},
        json={"name": "Лига инженеров", "level": 1},
    )
    assert created.status_code == 201
    division_id = created.json()["id"]

    listed = await api.client.get("/api/v1/admin/divisions", headers={"Authorization": header})
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["name"] == "Лига инженеров"

    updated = await api.client.patch(
        f"/api/v1/admin/divisions/{division_id}",
        headers={"Authorization": header},
        json={"name": "Лига магистров", "level": 2},
    )
    assert updated.status_code == 200
    assert updated.json() == {"id": division_id, "name": "Лига магистров", "level": 2}

    deleted = await api.client.delete(
        f"/api/v1/admin/divisions/{division_id}", headers={"Authorization": header}
    )
    assert deleted.status_code == 204
    assert await api.session.get(Division, division_id) is None


async def test_division_level_conflict(api: Api) -> None:
    header = await _admin(api)
    await make_division(api.session, level=1)

    response = await api.client.post(
        "/api/v1/admin/divisions",
        headers={"Authorization": header},
        json={"name": "Дубль", "level": 1},
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "DIVISION_LEVEL_EXISTS"


async def test_delete_division_in_use(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session)
    division = await make_division(api.session, level=1)
    await make_tournament(api.session, season, division=division)

    response = await api.client.delete(
        f"/api/v1/admin/divisions/{division.id}", headers={"Authorization": header}
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "IN_USE"


async def test_venues_crud(api: Api) -> None:
    header = await _admin(api)

    created = await api.client.post(
        "/api/v1/admin/venues",
        headers={"Authorization": header},
        json={"name": "Манеж", "address": "Бауманская 5"},
    )
    assert created.status_code == 201
    venue_id = created.json()["id"]

    listed = await api.client.get("/api/v1/admin/venues", headers={"Authorization": header})
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["address"] == "Бауманская 5"

    updated = await api.client.patch(
        f"/api/v1/admin/venues/{venue_id}",
        headers={"Authorization": header},
        json={"address": "Новый адрес"},
    )
    assert updated.status_code == 200
    assert updated.json()["address"] == "Новый адрес"

    # явный null очищает адрес
    cleared = await api.client.patch(
        f"/api/v1/admin/venues/{venue_id}",
        headers={"Authorization": header},
        json={"address": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["address"] is None
    venue = await api.session.get(Venue, venue_id)
    await api.session.refresh(venue)
    assert venue.address is None

    deleted = await api.client.delete(
        f"/api/v1/admin/venues/{venue_id}", headers={"Authorization": header}
    )
    assert deleted.status_code == 204
    assert await api.session.get(Venue, venue_id) is None


async def test_delete_venue_in_use(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session)
    tournament = await make_tournament(api.session, season)
    home, away = await make_team(api.session), await make_team(api.session)
    venue = await make_venue(api.session)
    await make_match(api.session, tournament, home, away, venue_id=venue.id)

    response = await api.client.delete(
        f"/api/v1/admin/venues/{venue.id}", headers={"Authorization": header}
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "IN_USE"
