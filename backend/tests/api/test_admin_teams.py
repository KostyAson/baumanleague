"""Панель админа: команды и аккаунты (ТЗ, 4.1, 4.2, 6.10; задача 4.4)."""

import io
from pathlib import Path

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select

from app.core.config import settings
from app.core.security import verify_password
from app.models import AuditLog, Team, User
from app.models.enums import UserRole
from tests.conftest import Api
from tests.factories import make_player, make_team, make_user

PASSWORD = "admin-secret-1"


def image_bytes(fmt: str = "PNG") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), (20, 30, 200)).save(buffer, format=fmt)
    return buffer.getvalue()


@pytest.fixture
def storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Перенаправляет media в tmp_path на время теста."""
    media = tmp_path / "media"
    monkeypatch.setattr(settings, "media_dir", media)
    return media


async def _login(client: AsyncClient, login: str, password: str) -> str:
    response = await client.post(
        "/api/v1/auth/login", json={"login": login, "password": password}
    )
    assert response.status_code == 200, response.text
    return f"Bearer {response.json()['access_token']}"


async def _admin(api: Api) -> str:
    await make_user(api.session, login="admin", password=PASSWORD, role=UserRole.ADMIN)
    return await _login(api.client, "admin", PASSWORD)


async def test_teams_endpoints_require_admin(api: Api) -> None:
    assert (await api.client.post("/api/v1/admin/teams", json={})).status_code == 401

    await make_user(api.session, login="ref", password=PASSWORD, role=UserRole.REFEREE)
    header = await _login(api.client, "ref", PASSWORD)
    response = await api.client.post(
        "/api/v1/admin/teams",
        headers={"Authorization": header},
        json={"name": "СМ", "short_name": "СМ"},
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN"


async def test_create_team_returns_credentials_once(api: Api) -> None:
    header = await _admin(api)
    captain = await make_player(api.session)

    response = await api.client.post(
        "/api/v1/admin/teams",
        headers={"Authorization": header},
        json={"name": "СМ-7", "short_name": "СМ-7", "captain_player_id": captain.id},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "СМ-7"
    assert body["captain_player_id"] == captain.id
    assert body["login"] == "team-sm-7"
    assert len(body["password"]) >= 12

    account = await api.session.scalar(select(User).where(User.login == "team-sm-7"))
    assert account is not None
    assert account.role == UserRole.CAPTAIN
    assert account.team_id == body["id"]
    assert verify_password(body["password"], account.password_hash)

    audit = await api.session.scalar(
        select(AuditLog).where(AuditLog.action == "team.create")
    )
    assert audit is not None


async def test_create_team_login_is_unique(api: Api) -> None:
    header = await _admin(api)
    first = await api.client.post(
        "/api/v1/admin/teams",
        headers={"Authorization": header},
        json={"name": "СМ", "short_name": "СМ"},
    )
    second = await api.client.post(
        "/api/v1/admin/teams",
        headers={"Authorization": header},
        json={"name": "СМ-2", "short_name": "СМ"},
    )

async def test_update_team_and_set_captain(api: Api) -> None:
    header = await _admin(api)
    team = await make_team(api.session)
    player = await make_player(api.session)

    updated = await api.client.patch(
        f"/api/v1/admin/teams/{team.id}",
        headers={"Authorization": header},
        json={"name": "Новое имя", "short_name": "НИ"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Новое имя"

    assigned = await api.client.put(
        f"/api/v1/admin/teams/{team.id}/captain",
        headers={"Authorization": header},
        json={"player_id": player.id},
    )
    assert assigned.status_code == 200
    assert assigned.json()["captain_player_id"] == player.id

    cleared = await api.client.put(
        f"/api/v1/admin/teams/{team.id}/captain",
        headers={"Authorization": header},
        json={"player_id": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["captain_player_id"] is None


async def test_reset_password_and_block_account(api: Api) -> None:
    header = await _admin(api)
    team = await make_team(api.session)
    account = await make_user(
        api.session, login="cap", password=PASSWORD, role=UserRole.CAPTAIN, team=team
    )

    reset = await api.client.post(
        f"/api/v1/admin/teams/{team.id}/account/reset-password",
        headers={"Authorization": header},
    )
    assert reset.status_code == 200
    new_password = reset.json()["password"]
    assert reset.json()["login"] == "cap"
    await api.session.refresh(account)
    assert account.token_version == 1
    assert verify_password(new_password, account.password_hash)

    blocked = await api.client.post(
        f"/api/v1/admin/teams/{team.id}/account/block",
        headers={"Authorization": header},
    )
    assert blocked.status_code == 200
    assert blocked.json()["is_active"] is False

    login = await api.client.post(
        "/api/v1/auth/login", json={"login": "cap", "password": new_password}
    )
    assert login.status_code == 403
    assert login.json()["detail"]["code"] == "ACCOUNT_BLOCKED"

    unblocked = await api.client.post(
        f"/api/v1/admin/teams/{team.id}/account/unblock",
        headers={"Authorization": header},
    )
    assert unblocked.status_code == 200
    assert unblocked.json()["is_active"] is True


async def test_team_logo_photo_upload_and_delete(api: Api, storage: Path) -> None:
    header = await _admin(api)
    team = await make_team(api.session)

    logo = await api.client.put(
        f"/api/v1/admin/teams/{team.id}/logo",
        headers={"Authorization": header},
        files={"file": ("logo.png", image_bytes("PNG"), "image/png")},
    )
    assert logo.status_code == 200
    first_url = logo.json()["url"]
    assert first_url.startswith("/media/teams/")
    first_path = storage / first_url.removeprefix("/media/")
    assert first_path.is_file()

    replaced = await api.client.put(
        f"/api/v1/admin/teams/{team.id}/logo",
        headers={"Authorization": header},
        files={"file": ("logo.jpg", image_bytes("JPEG"), "image/jpeg")},
    )
    assert replaced.status_code == 200
    assert replaced.json()["url"] != first_url
    assert not first_path.exists()

    photo = await api.client.put(
        f"/api/v1/admin/teams/{team.id}/photo",
        headers={"Authorization": header},
        files={"file": ("photo.webp", image_bytes("WEBP"), "image/webp")},
    )
    assert photo.status_code == 200
    photo_path = storage / photo.json()["url"].removeprefix("/media/")
    assert photo_path.is_file()

    deleted = await api.client.delete(
        f"/api/v1/admin/teams/{team.id}/photo", headers={"Authorization": header}
    )
    assert deleted.status_code == 204
    assert not photo_path.exists()
    team_row = await api.session.get(Team, team.id)
    assert team_row.photo_url is None


async def test_team_logo_invalid_image(api: Api, storage: Path) -> None:
    header = await _admin(api)
    team = await make_team(api.session)

    response = await api.client.put(
        f"/api/v1/admin/teams/{team.id}/logo",
        headers={"Authorization": header},
        files={"file": ("logo.png", b"not an image", "image/png")},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "INVALID_IMAGE"

