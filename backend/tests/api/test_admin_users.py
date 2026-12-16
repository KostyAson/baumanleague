"""Панель админа: аккаунты судей и админов (ТЗ, 4.3; задача 4.2)."""

from httpx import AsyncClient
from sqlalchemy import select

from app.core.security import verify_password
from app.models import AuditLog, MatchReferee, User
from app.models.enums import UserRole
from tests.conftest import Api
from tests.factories import (
    make_match,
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


async def _admin(api: Api, login: str = "admin") -> str:
    await make_user(api.session, login=login, password=PASSWORD, role=UserRole.ADMIN)
    return await _login(api.client, login, PASSWORD)


async def test_list_requires_authentication(api: Api) -> None:
    response = await api.client.get("/api/v1/admin/users")

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "UNAUTHORIZED"


async def test_list_forbidden_for_captain(api: Api) -> None:
    team = await make_team(api.session)
    await make_user(api.session, login="cap", password=PASSWORD, role=UserRole.CAPTAIN, team=team)
    header = await _login(api.client, "cap", PASSWORD)

    response = await api.client.get("/api/v1/admin/users", headers={"Authorization": header})

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN"


async def test_list_forbidden_for_referee(api: Api) -> None:
    await make_user(api.session, login="ref", password=PASSWORD, role=UserRole.REFEREE)
    header = await _login(api.client, "ref", PASSWORD)

    response = await api.client.get("/api/v1/admin/users", headers={"Authorization": header})

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN"


async def test_create_user_returns_password_once(api: Api) -> None:
    header = await _admin(api)

    response = await api.client.post(
        "/api/v1/admin/users",
        headers={"Authorization": header},
        json={"login": "ref1", "role": "referee", "full_name": "Судья Один"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["login"] == "ref1"
    assert body["role"] == "referee"
    assert body["full_name"] == "Судья Один"
    assert body["is_active"] is True
    assert len(body["password"]) >= 12

    user = await api.session.scalar(select(User).where(User.login == "ref1"))
    assert user is not None and verify_password(body["password"], user.password_hash)

    # В списке пароля нет
    listed = await api.client.get("/api/v1/admin/users", headers={"Authorization": header})
    item = next(entry for entry in listed.json()["items"] if entry["login"] == "ref1")
    assert "password" not in item


async def test_create_user_duplicate_login(api: Api) -> None:
    header = await _admin(api)
    payload = {"login": "ref1", "role": "referee"}
    await api.client.post("/api/v1/admin/users", headers={"Authorization": header}, json=payload)

    response = await api.client.post(
        "/api/v1/admin/users", headers={"Authorization": header}, json=payload
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "LOGIN_EXISTS"


async def test_create_user_rejects_captain_role(api: Api) -> None:
    header = await _admin(api)

    response = await api.client.post(
        "/api/v1/admin/users",
        headers={"Authorization": header},
        json={"login": "cap1", "role": "captain"},
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"


async def test_create_user_missing_fields_validation(api: Api) -> None:
    header = await _admin(api)

    response = await api.client.post(
        "/api/v1/admin/users", headers={"Authorization": header}, json={"login": "ref1"}
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"


async def test_list_excludes_captains_and_filters(api: Api) -> None:
    header = await _admin(api)
    await make_user(api.session, login="ref1", role=UserRole.REFEREE)
    team = await make_team(api.session)
    await make_user(api.session, login="team-cap", role=UserRole.CAPTAIN, team=team)

    response = await api.client.get("/api/v1/admin/users", headers={"Authorization": header})

    assert response.status_code == 200
    logins = {entry["login"] for entry in response.json()["items"]}
    assert logins == {"admin", "ref1"}

    only_refs = await api.client.get(
        "/api/v1/admin/users", headers={"Authorization": header}, params={"role": "referee"}
    )
    assert {entry["login"] for entry in only_refs.json()["items"]} == {"ref1"}

    found = await api.client.get(
        "/api/v1/admin/users", headers={"Authorization": header}, params={"search": "adm"}
    )
    assert [entry["login"] for entry in found.json()["items"]] == ["admin"]


async def test_update_user_full_name_and_block(api: Api) -> None:
    header = await _admin(api)
    created = await api.client.post(
        "/api/v1/admin/users",
        headers={"Authorization": header},
        json={"login": "ref1", "role": "referee", "full_name": "Старое"},
    )
    user_id = created.json()["id"]
    password = created.json()["password"]

    response = await api.client.patch(
        f"/api/v1/admin/users/{user_id}",
        headers={"Authorization": header},
        json={"full_name": "Новое", "is_active": False},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["full_name"] == "Новое" and body["is_active"] is False

    # Заблокированный аккаунт не входит (пароль верный, но аккаунт заблокирован)
    login = await api.client.post(
        "/api/v1/auth/login", json={"login": "ref1", "password": password}
    )
    assert login.status_code == 403
    assert login.json()["detail"]["code"] == "ACCOUNT_BLOCKED"


async def test_update_user_rejects_null_is_active(api: Api) -> None:
    """`is_active: null` — ошибка валидации 422, а не 409 от ограничения БД."""
    header = await _admin(api)
    user = await make_user(api.session, login="ref-null", role=UserRole.REFEREE)

    response = await api.client.patch(
        f"/api/v1/admin/users/{user.id}",
        headers={"Authorization": header},
        json={"is_active": None},
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"
    await api.session.refresh(user)
    assert user.is_active is True


async def test_update_captain_account_not_found(api: Api) -> None:
    header = await _admin(api)
    team = await make_team(api.session)
    captain = await make_user(api.session, login="team-cap", role=UserRole.CAPTAIN, team=team)

    response = await api.client.patch(
        f"/api/v1/admin/users/{captain.id}",
        headers={"Authorization": header},
        json={"is_active": False},
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "USER_NOT_FOUND"


async def test_reset_password_returns_new_password(api: Api) -> None:
    header = await _admin(api)
    created = await api.client.post(
        "/api/v1/admin/users",
        headers={"Authorization": header},
        json={"login": "ref1", "role": "referee"},
    )
    user_id = created.json()["id"]
    old_version = (await api.session.get(User, user_id)).token_version

    response = await api.client.post(
        f"/api/v1/admin/users/{user_id}/reset-password", headers={"Authorization": header}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["login"] == "ref1" and len(body["password"]) >= 12

    user = await api.session.get(User, user_id)
    assert user.token_version == old_version + 1
    assert verify_password(body["password"], user.password_hash)

    # Новый пароль работает
    assert await _login(api.client, "ref1", body["password"])


async def test_reset_password_not_found(api: Api) -> None:
    header = await _admin(api)

    response = await api.client.post(
        "/api/v1/admin/users/999999/reset-password", headers={"Authorization": header}
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "USER_NOT_FOUND"


# --- Удаление аккаунта (этап 3 fix_plan: 3.9) ------------------------------------------------


async def test_delete_staff_user_and_audit(api: Api) -> None:
    """Штатный аккаунт без назначений удаляется, аудит `user.delete` (3.9)."""
    header = await _admin(api)
    created = await api.client.post(
        "/api/v1/admin/users",
        headers={"Authorization": header},
        json={"login": "ref-del", "role": "referee"},
    )
    user_id = created.json()["id"]

    response = await api.client.delete(
        f"/api/v1/admin/users/{user_id}", headers={"Authorization": header}
    )

    assert response.status_code == 204
    assert await api.session.get(User, user_id) is None
    audit = await api.session.scalar(select(AuditLog).where(AuditLog.action == "user.delete"))
    assert audit is not None and audit.entity == "user" and audit.entity_id == user_id


async def test_delete_self_is_forbidden(api: Api) -> None:
    """Свой аккаунт удалить нельзя: 409 `CANNOT_DELETE_SELF` (3.9)."""
    admin = await make_user(api.session, login="admin", password=PASSWORD, role=UserRole.ADMIN)
    header = await _login(api.client, "admin", PASSWORD)

    response = await api.client.delete(
        f"/api/v1/admin/users/{admin.id}", headers={"Authorization": header}
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "CANNOT_DELETE_SELF"
    assert await api.session.get(User, admin.id) is not None


async def test_delete_assigned_referee_is_forbidden(api: Api) -> None:
    """Судью, назначенного на матчи, удалить нельзя: 409 `USER_ASSIGNED_AS_REFEREE` (3.9)."""
    header = await _admin(api)
    referee = await make_user(
        api.session, login="ref-assigned", password=PASSWORD, role=UserRole.REFEREE
    )
    season = await make_season(api.session)
    tournament = await make_tournament(api.session, season)
    home, away = await make_team(api.session), await make_team(api.session)
    match = await make_match(api.session, tournament, home, away)
    api.session.add(MatchReferee(match_id=match.id, user_id=referee.id))
    await api.session.flush()

    response = await api.client.delete(
        f"/api/v1/admin/users/{referee.id}", headers={"Authorization": header}
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "USER_ASSIGNED_AS_REFEREE"
    assert await api.session.get(User, referee.id) is not None


async def test_delete_user_not_found_and_captain_rejected(api: Api) -> None:
    header = await _admin(api)
    team = await make_team(api.session)
    captain = await make_user(
        api.session, login="cap-del", password=PASSWORD, role=UserRole.CAPTAIN, team=team
    )

    missing = await api.client.delete(
        "/api/v1/admin/users/999999", headers={"Authorization": header}
    )
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "USER_NOT_FOUND"

    captain_response = await api.client.delete(
        f"/api/v1/admin/users/{captain.id}", headers={"Authorization": header}
    )
    assert captain_response.status_code == 404
    assert captain_response.json()["detail"]["code"] == "USER_NOT_FOUND"
