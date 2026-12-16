"""Панель админа: игроки (ТЗ, 4.3, 6.2, 6.8, 6.10; задача 4.5; этап 3 fix_plan)."""

import io
from datetime import date
from pathlib import Path

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select

from app.core.config import settings
from app.models import AuditLog, Player
from app.models.enums import LeftVia, UserRole
from tests.conftest import Api
from tests.factories import (
    make_membership,
    make_player,
    make_season,
    make_team,
    make_user,
)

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


# --- Список, карточка и удаление (этап 3 fix_plan: 3.2, 3.7) ---------------------------------


async def test_list_players_search_filters_and_team(api: Api) -> None:
    """Список игроков: поиск, команда, свободные агенты, легионеры, текущая команда (3.2)."""
    header = await _admin(api)
    season = await make_season(api.session, is_current=True)
    team = await make_team(api.session)
    in_team = await make_player(api.session, last_name="Командный", is_legionnaire=True)
    free = await make_player(api.session, last_name="Свободный")
    await make_membership(api.session, in_team, team, season)

    response = await api.client.get(
        "/api/v1/admin/players", headers={"Authorization": header}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert [item["last_name"] for item in body["items"]] == ["Командный", "Свободный"]
    first = body["items"][0]
    assert first["is_legionnaire"] is True
    assert first["team"]["id"] == team.id
    assert body["items"][1]["team"] is None

    by_team = await api.client.get(
        "/api/v1/admin/players",
        headers={"Authorization": header},
        params={"team": team.id},
    )
    assert [item["id"] for item in by_team.json()["items"]] == [in_team.id]

    only_free = await api.client.get(
        "/api/v1/admin/players",
        headers={"Authorization": header},
        params={"free_agent": True},
    )
    assert [item["id"] for item in only_free.json()["items"]] == [free.id]

    only_legionnaires = await api.client.get(
        "/api/v1/admin/players",
        headers={"Authorization": header},
        params={"legionnaire": True},
    )
    assert [item["id"] for item in only_legionnaires.json()["items"]] == [in_team.id]

    not_legionnaires = await api.client.get(
        "/api/v1/admin/players",
        headers={"Authorization": header},
        params={"legionnaire": False},
    )
    assert [item["id"] for item in not_legionnaires.json()["items"]] == [free.id]

    by_search = await api.client.get(
        "/api/v1/admin/players",
        headers={"Authorization": header},
        params={"search": "своб"},
    )
    assert [item["id"] for item in by_search.json()["items"]] == [free.id]


async def test_player_detail_memberships_captain_of_and_team(api: Api) -> None:
    """Карточка игрока: текущая команда, история членств, капитанство (3.2)."""
    header = await _admin(api)
    past = await make_season(api.session, is_current=False)
    current = await make_season(api.session, is_current=True)
    team, new_team = await make_team(api.session), await make_team(api.session)
    player = await make_player(api.session, last_name="Капитан")
    new_team.captain_player_id = player.id
    await api.session.flush()
    await make_membership(
        api.session,
        player,
        team,
        past,
        joined_on=past.start_date,
        left_on=past.end_date,
        left_via=LeftVia.SEASON_END,
    )
    active = await make_membership(api.session, player, new_team, current)

    response = await api.client.get(
        f"/api/v1/admin/players/{player.id}", headers={"Authorization": header}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == player.id
    assert body["team"]["id"] == new_team.id
    assert body["captain_of"]["id"] == new_team.id
    assert [item["membership_id"] for item in body["memberships"]] == [active.id, body["memberships"][1]["membership_id"]]
    current_entry, past_entry = body["memberships"]
    assert current_entry["team"]["id"] == new_team.id
    assert current_entry["season"]["id"] == current.id
    assert current_entry["left_on"] is None
    assert past_entry["team"]["id"] == team.id
    assert past_entry["season"]["id"] == past.id
    assert past_entry["left_via"] == "season_end"

    missing = await api.client.get(
        f"/api/v1/admin/players/{player.id + 1000}", headers={"Authorization": header}
    )
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "PLAYER_NOT_FOUND"


async def test_delete_player_clears_captain_and_audits(api: Api) -> None:
    """Игрок без истории удаляется, отметка капитана снимается, аудит `player.delete` (3.7)."""
    header = await _admin(api)
    team = await make_team(api.session)
    player = await make_player(api.session)
    team.captain_player_id = player.id
    await api.session.flush()

    response = await api.client.delete(
        f"/api/v1/admin/players/{player.id}", headers={"Authorization": header}
    )

    assert response.status_code == 204
    assert await api.session.get(Player, player.id) is None
    await api.session.refresh(team)
    assert team.captain_player_id is None
    audit = await api.session.scalar(select(AuditLog).where(AuditLog.action == "player.delete"))
    assert audit is not None and audit.entity_id == player.id


async def test_delete_player_with_history_conflict_in_use(api: Api) -> None:
    """Игрока с историей удалить нельзя: 409 `IN_USE` со списком ссылок (3.7)."""
    header = await _admin(api)
    season = await make_season(api.session, is_current=True)
    team = await make_team(api.session)
    player = await make_player(api.session)
    await make_membership(api.session, player, team, season)

    response = await api.client.delete(
        f"/api/v1/admin/players/{player.id}", headers={"Authorization": header}
    )

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "IN_USE"
    assert "членства" in detail["message"]
    assert await api.session.get(Player, player.id) is not None


async def test_delete_player_not_found(api: Api) -> None:
    header = await _admin(api)

    response = await api.client.delete(
        "/api/v1/admin/players/999999", headers={"Authorization": header}
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "PLAYER_NOT_FOUND"
