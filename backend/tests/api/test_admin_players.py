"""Панель админа: игроки (ТЗ, 4.3, 6.2, 6.8, 6.10; задача 4.5)."""

import io
from datetime import date
from pathlib import Path

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select

from app.core.config import settings
from app.models import AuditLog, Player
from app.models.enums import UserRole
from tests.conftest import Api
from tests.factories import make_membership, make_player, make_season, make_team, make_user

PASSWORD = "admin-secret-1"


def image_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), (10, 200, 60)).save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture
def storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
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


async def test_players_endpoints_require_admin(api: Api) -> None:
    assert (await api.client.post("/api/v1/admin/players", json={})).status_code == 401

    await make_user(api.session, login="ref", password=PASSWORD, role=UserRole.REFEREE)
    header = await _login(api.client, "ref", PASSWORD)
    response = await api.client.post(
        "/api/v1/admin/players",
        headers={"Authorization": header},
        json={"last_name": "Иванов", "first_name": "Иван"},
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN"


async def test_create_player_returns_duplicates(api: Api) -> None:
    header = await _admin(api)
    birth = date(2003, 5, 10)
    existing = await make_player(
        api.session, last_name="Иванов", first_name="Иван", birth_date=birth
    )

    response = await api.client.post(
        "/api/v1/admin/players",
        headers={"Authorization": header},
        json={
            "last_name": "иванов",
            "first_name": "ИВАН",
            "birth_date": birth.isoformat(),
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["player"]["last_name"] == "иванов"
    assert [item["id"] for item in body["duplicates"]] == [existing.id]
    assert body["player"]["is_legionnaire"] is False
    assert await api.session.scalar(
        select(AuditLog).where(AuditLog.action == "player.create")
    )


async def test_update_player_and_legionnaire(api: Api) -> None:
    header = await _admin(api)
    player = await make_player(api.session)

    updated = await api.client.patch(
        f"/api/v1/admin/players/{player.id}",
        headers={"Authorization": header},
        json={"last_name": "Петров", "first_name": "Пётр"},
    )
    assert updated.status_code == 200
    assert updated.json()["last_name"] == "Петров"

    legionnaire = await api.client.put(
        f"/api/v1/admin/players/{player.id}/legionnaire",
        headers={"Authorization": header},
        json={"is_legionnaire": True},
    )
    assert legionnaire.status_code == 200
    assert legionnaire.json()["is_legionnaire"] is True
    row = await api.session.get(Player, player.id)
    assert row.is_legionnaire is True


async def test_player_photo_upload(api: Api, storage: Path) -> None:
    header = await _admin(api)
    player = await make_player(api.session)

    response = await api.client.put(
        f"/api/v1/admin/players/{player.id}/photo",
        headers={"Authorization": header},
        files={"file": ("photo.png", image_bytes(), "image/png")},
    )

    assert response.status_code == 200
    url = response.json()["url"]
    assert url.startswith("/media/players/")
    assert (storage / url.removeprefix("/media/")).is_file()
    row = await api.session.get(Player, player.id)
    assert row.photo_url == url


async def test_legionnaire_limit_for_team(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session, is_current=True)
    team = await make_team(api.session)
    first = await make_player(api.session)
    second = await make_player(api.session)
    await make_membership(api.session, first, team, season)
    await make_membership(api.session, second, team, season)

    marked = await api.client.put(
        f"/api/v1/admin/players/{first.id}/legionnaire",
        headers={"Authorization": header},
        json={"is_legionnaire": True},
    )
    assert marked.status_code == 200

    response = await api.client.put(
        f"/api/v1/admin/players/{second.id}/legionnaire",
        headers={"Authorization": header},
        json={"is_legionnaire": True},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "LEGIONNAIRE_LIMIT"

