"""Панель админа: команды и аккаунты (ТЗ, 4.1, 4.2, 6.10; задача 4.4; этап 3 fix_plan)."""

import io
from datetime import date
from pathlib import Path

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select

from app.core.config import settings
from app.core.security import verify_password
from app.models import AuditLog, Team, User
from app.models.enums import LeftVia, UserRole
from tests.conftest import Api
from tests.factories import (
    make_division,
    make_membership,
    make_player,
    make_season,
    make_team,
    make_tournament,
    make_user,
)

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


# --- Список, карточка, состав и удаление (этап 3 fix_plan: 3.1, 3.3, 3.6) ---------------------


async def test_list_teams_with_account_captain_and_search(api: Api) -> None:
    """Список команд: логин аккаунта, блокировка, капитан и поиск по названию (задача 3.1)."""
    header = await _admin(api)
    first = await make_team(api.session, name="Альфа")
    second = await make_team(api.session, name="Бета")
    captain = await make_player(api.session)
    first.captain_player_id = captain.id
    account_first = await make_user(
        api.session, login="team-alfa", password=PASSWORD, role=UserRole.CAPTAIN, team=first
    )
    await make_user(
        api.session, login="team-beta", password=PASSWORD, role=UserRole.CAPTAIN, team=second
    )
    account_first.is_active = False
    await api.session.flush()

    response = await api.client.get(
        "/api/v1/admin/teams", headers={"Authorization": header}
    )
    assert response.status_code == 200
    body = response.json()
    assert (body["total"], body["limit"], body["offset"]) == (2, 20, 0)
    assert [item["name"] for item in body["items"]] == ["Альфа", "Бета"]
    alfa = body["items"][0]
    assert alfa["account_login"] == "team-alfa"
    assert alfa["is_active"] is False
    assert alfa["captain_player_id"] == captain.id
    assert alfa["captain"]["id"] == captain.id
    beta = body["items"][1]
    assert beta["account_login"] == "team-beta"
    assert beta["is_active"] is True
    assert beta["captain"] is None

    found = await api.client.get(
        "/api/v1/admin/teams",
        headers={"Authorization": header},
        params={"search": "альф"},
    )
    assert [item["name"] for item in found.json()["items"]] == ["Альфа"]

    paged = await api.client.get(
        "/api/v1/admin/teams",
        headers={"Authorization": header},
        params={"limit": 1, "offset": 1},
    )
    assert paged.json()["total"] == 2
    assert [item["name"] for item in paged.json()["items"]] == ["Бета"]


async def test_team_detail_account_division_and_squad(api: Api) -> None:
    """Карточка команды: аккаунт, капитан, дивизион и текущий состав с `membership_id` (3.1)."""
    header = await _admin(api)
    season = await make_season(api.session, is_current=True)
    division = await make_division(api.session, level=1)
    team = await make_team(api.session)
    captain = await make_player(api.session)
    player = await make_player(api.session, is_legionnaire=True)
    team.captain_player_id = captain.id
    await api.session.flush()
    account = await make_user(
        api.session, login="team-x", password=PASSWORD, role=UserRole.CAPTAIN, team=team
    )
    await make_tournament(api.session, season, division=division, teams=[team])
    membership = await make_membership(api.session, player, team, season)

    response = await api.client.get(
        f"/api/v1/admin/teams/{team.id}", headers={"Authorization": header}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == team.id
    assert body["account"] == {
        "id": account.id,
        "login": "team-x",
        "team_id": team.id,
        "full_name": None,
        "is_active": True,
    }
    assert body["captain"]["id"] == captain.id
    assert body["division"] == {"id": division.id, "name": division.name, "level": 1}
    assert len(body["players"]) == 1
    entry = body["players"][0]
    assert entry["membership_id"] == membership.id
    assert entry["player"]["id"] == player.id
    assert entry["is_legionnaire"] is True
    assert entry["joined_via"] == "initial"
    assert entry["left_on"] is None

    missing = await api.client.get(
        f"/api/v1/admin/teams/{team.id + 1000}", headers={"Authorization": header}
    )
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "TEAM_NOT_FOUND"


async def test_team_squad_by_season_includes_closed_memberships(api: Api) -> None:
    """Состав команды для админа: `membership_id`, даты и способы, закрытые членства (3.3)."""
    header = await _admin(api)
    season = await make_season(
        api.session, is_current=True, start_date=date(2026, 9, 1), end_date=date(2026, 12, 30)
    )
    team = await make_team(api.session)
    active = await make_player(api.session, last_name="Активный")
    released = await make_player(api.session, last_name="Ушедший")
    active_membership = await make_membership(
        api.session, active, team, season, joined_on=date(2026, 9, 1)
    )
    active_membership.shirt_number = 7
    closed = await make_membership(
        api.session,
        released,
        team,
        season,
        joined_on=date(2026, 9, 1),
        left_on=date(2026, 10, 1),
        left_via=LeftVia.RELEASE,
    )
    await api.session.flush()

    response = await api.client.get(
        f"/api/v1/admin/teams/{team.id}/squad", headers={"Authorization": header}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["season"]["id"] == season.id
    assert len(body["players"]) == 2
    rows = {row["membership_id"]: row for row in body["players"]}
    assert rows[active_membership.id]["shirt_number"] == 7
    assert rows[active_membership.id]["left_on"] is None
    assert rows[active_membership.id]["joined_via"] == "initial"
    assert rows[closed.id]["left_on"] == "2026-10-01"
    assert rows[closed.id]["left_via"] == "release"
    assert rows[closed.id]["joined_on"] == "2026-09-01"

    explicit = await api.client.get(
        f"/api/v1/admin/teams/{team.id}/squad",
        headers={"Authorization": header},
        params={"season": season.id},
    )
    assert explicit.status_code == 200
    assert explicit.json()["season"]["id"] == season.id

    missing = await api.client.get(
        f"/api/v1/admin/teams/{team.id + 1000}/squad", headers={"Authorization": header}
    )
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "TEAM_NOT_FOUND"


async def test_delete_empty_team_cascades_account(api: Api) -> None:
    """Пустая команда удаляется вместе с аккаунтом и пишет аудит `team.delete` (3.6)."""
    header = await _admin(api)
    team = await make_team(api.session)
    account = await make_user(
        api.session, login="team-empty", password=PASSWORD, role=UserRole.CAPTAIN, team=team
    )

    response = await api.client.delete(
        f"/api/v1/admin/teams/{team.id}", headers={"Authorization": header}
    )

    assert response.status_code == 204
    assert await api.session.get(Team, team.id) is None
    assert await api.session.get(User, account.id) is None
    audit = await api.session.scalar(select(AuditLog).where(AuditLog.action == "team.delete"))
    assert audit is not None
    assert audit.entity == "team" and audit.entity_id == team.id


async def test_delete_team_with_history_conflict_in_use(api: Api) -> None:
    """Команду с историей удалить нельзя: 409 `IN_USE` со списком ссылок (3.6)."""
    header = await _admin(api)
    season = await make_season(api.session, is_current=True)
    team = await make_team(api.session)
    division = await make_division(api.session, level=1)
    player = await make_player(api.session)
    await make_membership(api.session, player, team, season)
    await make_tournament(api.session, season, division=division, teams=[team])

    response = await api.client.delete(
        f"/api/v1/admin/teams/{team.id}", headers={"Authorization": header}
    )

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "IN_USE"
    assert "членства" in detail["message"]
    assert "участие в турнирах" in detail["message"]
    assert await api.session.get(Team, team.id) is not None


async def test_delete_team_not_found(api: Api) -> None:
    header = await _admin(api)

    response = await api.client.delete(
        "/api/v1/admin/teams/999999", headers={"Authorization": header}
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "TEAM_NOT_FOUND"
