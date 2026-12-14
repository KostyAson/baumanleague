"""Панель админа: типы наград и ручные награды (ТЗ, раздел 7; задача 4.8)."""

from httpx import AsyncClient

from app.models import AwardType, PlayerAward
from app.models.enums import UserRole
from tests.conftest import Api
from tests.factories import (
    make_award_type,
    make_player,
    make_player_award,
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


async def test_awards_endpoints_require_admin(api: Api) -> None:
    assert (await api.client.get("/api/v1/admin/award-types")).status_code == 401
    assert (await api.client.get("/api/v1/admin/player-awards")).status_code == 401

    await make_user(api.session, login="ref", password=PASSWORD, role=UserRole.REFEREE)
    header = await _login(api.client, "ref", PASSWORD)
    response = await api.client.get(
        "/api/v1/admin/award-types", headers={"Authorization": header}
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN"


async def test_award_types_crud(api: Api) -> None:
    header = await _admin(api)

    created = await api.client.post(
        "/api/v1/admin/award-types",
        headers={"Authorization": header},
        json={"name": "Лучший вратарь"},
    )
    assert created.status_code == 201
    award_type_id = created.json()["id"]

    listed = await api.client.get(
        "/api/v1/admin/award-types", headers={"Authorization": header}
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["name"] == "Лучший вратарь"

    renamed = await api.client.patch(
        f"/api/v1/admin/award-types/{award_type_id}",
        headers={"Authorization": header},
        json={"name": "Лучший голкипер"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Лучший голкипер"

    duplicate = await api.client.post(
        "/api/v1/admin/award-types",
        headers={"Authorization": header},
        json={"name": "Лучший голкипер"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "AWARD_TYPE_EXISTS"

    deleted = await api.client.delete(
        f"/api/v1/admin/award-types/{award_type_id}",
        headers={"Authorization": header},
    )
    assert deleted.status_code == 204
    assert await api.session.get(AwardType, award_type_id) is None


async def test_delete_award_type_in_use(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session)
    award_type = await make_award_type(api.session)
    player = await make_player(api.session)
    await make_player_award(api.session, award_type, season, player)

    response = await api.client.delete(
        f"/api/v1/admin/award-types/{award_type.id}",
        headers={"Authorization": header},
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "IN_USE"


async def test_player_awards_crud(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session)
    team = await make_team(api.session)
    tournament = await make_tournament(api.session, season)
    award_type = await make_award_type(api.session)
    player = await make_player(api.session)

    created = await api.client.post(
        "/api/v1/admin/player-awards",
        headers={"Authorization": header},
        json={
            "award_type_id": award_type.id,
            "season_id": season.id,
            "player_id": player.id,
            "tournament_id": tournament.id,
            "team_id": team.id,
        },
    )
    assert created.status_code == 201
    award_id = created.json()["id"]
    assert created.json()["tournament_id"] == tournament.id

    listed = await api.client.get(
        "/api/v1/admin/player-awards",
        headers={"Authorization": header},
        params={"season": season.id, "player": player.id},
    )
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["items"]] == [award_id]

    item = await api.client.get(
        f"/api/v1/admin/player-awards/{award_id}", headers={"Authorization": header}
    )
    assert item.status_code == 200
    assert item.json()["team_id"] == team.id

    updated = await api.client.patch(
        f"/api/v1/admin/player-awards/{award_id}",
        headers={"Authorization": header},
        json={"tournament_id": None, "team_id": None},
    )
    assert updated.status_code == 200
    assert updated.json()["tournament_id"] is None
    assert updated.json()["team_id"] is None

    invalid = await api.client.patch(
        f"/api/v1/admin/player-awards/{award_id}",
        headers={"Authorization": header},
        json={"player_id": None},
    )
    assert invalid.status_code == 400
    assert invalid.json()["detail"]["code"] == "VALIDATION_ERROR"

    deleted = await api.client.delete(
        f"/api/v1/admin/player-awards/{award_id}", headers={"Authorization": header}
    )
    assert deleted.status_code == 204
    assert await api.session.get(PlayerAward, award_id) is None
