"""Панель админа: журнал аудита (ТЗ, 4.3; задача 4.2)."""

from httpx import AsyncClient

from app.models.enums import UserRole
from app.services import audit as audit_service
from tests.conftest import Api
from tests.factories import make_user

PASSWORD = "admin-secret-1"


async def _login(client: AsyncClient, login: str, password: str) -> str:
    response = await client.post(
        "/api/v1/auth/login", json={"login": login, "password": password}
    )
    assert response.status_code == 200, response.text
    return f"Bearer {response.json()['access_token']}"


async def _admin(api: Api) -> tuple[str, int]:
    admin = await make_user(api.session, login="admin", password=PASSWORD, role=UserRole.ADMIN)
    return await _login(api.client, "admin", PASSWORD), admin.id


async def test_audit_requires_admin(api: Api) -> None:
    assert (await api.client.get("/api/v1/admin/audit")).status_code == 401

    await make_user(api.session, login="ref", password=PASSWORD, role=UserRole.REFEREE)
    header = await _login(api.client, "ref", PASSWORD)
    response = await api.client.get("/api/v1/admin/audit", headers={"Authorization": header})

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN"


async def test_audit_list_newest_first(api: Api) -> None:
    header, admin_id = await _admin(api)
    for index in range(3):
        await audit_service.log_action(api.session, admin_id, f"team.create.{index}", "team", index)

    response = await api.client.get("/api/v1/admin/audit", headers={"Authorization": header})

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert [entry["action"] for entry in body["items"]] == [
        "team.create.2",
        "team.create.1",
        "team.create.0",
    ]
    first = body["items"][0]
    assert first["user_id"] == admin_id
    assert first["entity"] == "team"
    assert first["entity_id"] == 2
    assert first["created_at"] is not None


async def test_audit_filters(api: Api) -> None:
    header, admin_id = await _admin(api)
    await audit_service.log_action(api.session, admin_id, "team.create", "team", 1)
    await audit_service.log_action(api.session, None, "venue.create", "venue", 2)

    by_action = await api.client.get(
        "/api/v1/admin/audit", headers={"Authorization": header}, params={"action": "team.create"}
    )
    assert by_action.json()["total"] == 1

    by_entity = await api.client.get(
        "/api/v1/admin/audit", headers={"Authorization": header}, params={"entity": "venue"}
    )
    assert by_entity.json()["total"] == 1

    by_user = await api.client.get(
        "/api/v1/admin/audit", headers={"Authorization": header}, params={"user_id": admin_id}
    )
    assert by_user.json()["total"] == 1


async def test_audit_pagination(api: Api) -> None:
    header, admin_id = await _admin(api)
    for index in range(3):
        await audit_service.log_action(api.session, admin_id, f"action.{index}", "entity", index)

    response = await api.client.get(
        "/api/v1/admin/audit", headers={"Authorization": header}, params={"limit": 2, "offset": 1}
    )

    body = response.json()
    assert (body["total"], body["limit"], body["offset"]) == (3, 2, 1)
    assert [entry["action"] for entry in body["items"]] == ["action.1", "action.0"]
