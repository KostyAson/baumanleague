"""Авторизация: `/auth/*` (ТЗ, разделы 4.1, 11; задача 4.1)."""

import pytest
from httpx import AsyncClient

from app.core.rate_limit import login_rate_limiter
from app.core.security import decode_token
from app.models.enums import UserRole
from tests.conftest import Api
from tests.factories import make_team, make_user

PASSWORD = "secret-123"


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    """Ограничитель частоты — общий на процесс: между тестами его надо очищать."""
    login_rate_limiter.clear()
    yield
    login_rate_limiter.clear()


async def _login(client: AsyncClient, login: str, password: str = PASSWORD):
    return await client.post(
        "/api/v1/auth/login", json={"login": login, "password": password}
    )


async def _auth_header(client: AsyncClient, login: str, password: str = PASSWORD) -> str:
    response = await _login(client, login, password)
    assert response.status_code == 200
    return f"Bearer {response.json()['access_token']}"


async def test_login_returns_tokens(api: Api) -> None:
    user = await make_user(api.session, login="cap", password=PASSWORD, role=UserRole.ADMIN)

    response = await _login(api.client, "cap")

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 30 * 60
    assert decode_token(body["access_token"], "access")["sub"] == str(user.id)
    assert decode_token(body["refresh_token"], "refresh")["sub"] == str(user.id)


async def test_login_wrong_password(api: Api) -> None:
    await make_user(api.session, login="cap", password=PASSWORD)

    response = await _login(api.client, "cap", "wrong")

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_CREDENTIALS"


async def test_login_unknown_user(api: Api) -> None:
    response = await _login(api.client, "nobody")

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_CREDENTIALS"


async def test_login_blocked_account(api: Api) -> None:
    user = await make_user(api.session, login="cap", password=PASSWORD)
    user.is_active = False
    await api.session.flush()

    response = await _login(api.client, "cap")

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "ACCOUNT_BLOCKED"


async def test_login_rate_limited(api: Api) -> None:
    await make_user(api.session, login="cap", password=PASSWORD)

    for _ in range(5):
        response = await _login(api.client, "cap", "wrong")
        assert response.status_code == 401

    # Шестая попытка (даже с верным паролем) блокируется
    response = await _login(api.client, "cap", PASSWORD)
    assert response.status_code == 429
    assert response.json()["detail"]["code"] == "TOO_MANY_ATTEMPTS"


async def test_login_rate_limit_is_per_login(api: Api) -> None:
    await make_user(api.session, login="first", password=PASSWORD)
    await make_user(api.session, login="second", password=PASSWORD)

    for _ in range(5):
        await _login(api.client, "first", "wrong")

    # Счётчик другого логина не задет
    response = await _login(api.client, "second", PASSWORD)
    assert response.status_code == 200


async def test_me_requires_token(api: Api) -> None:
    response = await api.client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "UNAUTHORIZED"


async def test_me_invalid_token(api: Api) -> None:
    response = await api.client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer not-a-token"}
    )

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "UNAUTHORIZED"


async def test_me_returns_profile(api: Api) -> None:
    team = await make_team(api.session)
    user = await make_user(
        api.session, login="team-cap", password=PASSWORD, role=UserRole.CAPTAIN, team=team
    )

    header = await _auth_header(api.client, "team-cap")
    response = await api.client.get("/api/v1/auth/me", headers={"Authorization": header})

    assert response.status_code == 200
    assert response.json() == {
        "id": user.id,
        "login": "team-cap",
        "full_name": None,
        "role": "captain",
        "team_id": team.id,
        "is_active": True,
    }


async def test_me_rejects_refresh_token(api: Api) -> None:
    await make_user(api.session, login="cap", password=PASSWORD)
    tokens = (await _login(api.client, "cap")).json()

    response = await api.client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['refresh_token']}"}
    )

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "UNAUTHORIZED"


async def test_refresh_returns_new_tokens(api: Api) -> None:
    await make_user(api.session, login="cap", password=PASSWORD)
    tokens = (await _login(api.client, "cap")).json()

    response = await api.client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )

    assert response.status_code == 200
    body = response.json()
    assert decode_token(body["access_token"], "access") is not None
    assert body["token_type"] == "bearer"


async def test_refresh_rejects_access_token(api: Api) -> None:
    await make_user(api.session, login="cap", password=PASSWORD)
    tokens = (await _login(api.client, "cap")).json()

    response = await api.client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["access_token"]}
    )

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "UNAUTHORIZED"


async def test_refresh_rejects_garbage(api: Api) -> None:
    response = await api.client.post("/api/v1/auth/refresh", json={"refresh_token": "garbage"})

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "UNAUTHORIZED"


async def test_change_password_revokes_tokens(api: Api) -> None:
    """После смены пароля старые access- и refresh-токены перестают действовать (ТЗ, 11)."""
    await make_user(api.session, login="cap", password=PASSWORD)
    tokens = (await _login(api.client, "cap")).json()
    access_header = {"Authorization": f"Bearer {tokens['access_token']}"}

    # до смены пароля токен работает
    assert (await api.client.get("/api/v1/auth/me", headers=access_header)).status_code == 200

    response = await api.client.post(
        "/api/v1/auth/change-password",
        headers=access_header,
        json={"old_password": PASSWORD, "new_password": "new-secret-456"},
    )
    assert response.status_code == 204
    assert response.content == b""

    # старый access отозван (ver изменился)
    revoked = await api.client.get("/api/v1/auth/me", headers=access_header)
    assert revoked.status_code == 401
    assert revoked.json()["detail"]["code"] == "TOKEN_REVOKED"

    # старый refresh тоже отозван
    refreshed = await api.client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refreshed.status_code == 401
    assert refreshed.json()["detail"]["code"] == "TOKEN_REVOKED"

    # новый пароль работает, старый — нет
    assert (await _login(api.client, "cap", "new-secret-456")).status_code == 200
    assert (await _login(api.client, "cap", PASSWORD)).status_code == 401


async def test_change_password_wrong_old(api: Api) -> None:
    await make_user(api.session, login="cap", password=PASSWORD)
    header = await _auth_header(api.client, "cap")

    response = await api.client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": header},
        json={"old_password": "wrong", "new_password": "new-secret-456"},
    )

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_CREDENTIALS"


async def test_change_password_too_short(api: Api) -> None:
    await make_user(api.session, login="cap", password=PASSWORD)
    header = await _auth_header(api.client, "cap")

    response = await api.client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": header},
        json={"old_password": PASSWORD, "new_password": "short"},
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"


async def test_change_password_requires_token(api: Api) -> None:
    response = await api.client.post(
        "/api/v1/auth/change-password",
        json={"old_password": PASSWORD, "new_password": "new-secret-456"},
    )

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "UNAUTHORIZED"


async def test_login_missing_fields_validation(api: Api) -> None:
    response = await api.client.post("/api/v1/auth/login", json={"login": "cap"})

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"

