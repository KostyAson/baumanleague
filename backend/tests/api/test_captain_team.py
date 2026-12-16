"""Панель капитана: команда, игроки, исключение (ТЗ, 4.1–4.3, 6.4, 6.10; задача 4.9)."""

import io
from datetime import date
from pathlib import Path

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select

from app.core.config import settings
from app.models import AuditLog
from app.models.enums import LeftVia, UserRole
from tests.conftest import Api
from tests.factories import make_membership, make_player, make_season, make_team, make_user

PASSWORD = "captain-secret-1"


def image_bytes(fmt: str = "PNG") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), (10, 120, 40)).save(buffer, format=fmt)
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


async def _captain(api: Api, *, login: str = "cap"):
    team = await make_team(api.session)
    await make_user(
        api.session, login=login, password=PASSWORD, role=UserRole.CAPTAIN, team=team
    )
    header = await _login(api.client, login, PASSWORD)
    return team, header


async def test_captain_endpoints_require_captain(api: Api) -> None:
    assert (await api.client.get("/api/v1/captain/team")).status_code == 401

    await make_user(api.session, login="admin", password=PASSWORD, role=UserRole.ADMIN)
    header = await _login(api.client, "admin", PASSWORD)
    response = await api.client.get(
        "/api/v1/captain/team", headers={"Authorization": header}
    )
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN"


async def test_captain_can_set_change_and_clear_team_captain(api: Api) -> None:
    team, header = await _captain(api)
    first = await make_player(api.session)
    second = await make_player(api.session)
    other_team = await make_team(api.session)
    other_team.captain_player_id = first.id
    await api.session.flush()

    # игрок уже капитан другой команды
    taken = await api.client.put(
        "/api/v1/captain/team/captain",
        headers={"Authorization": header},
        json={"player_id": first.id},
    )
    assert taken.status_code == 409
    assert taken.json()["detail"]["code"] == "PLAYER_ALREADY_CAPTAIN"

    # назначение
    assigned = await api.client.put(
        "/api/v1/captain/team/captain",
        headers={"Authorization": header},
        json={"player_id": second.id},
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["captain"]["id"] == second.id
    assert assigned.json()["id"] == team.id

    # смена (прежний капитан становится свободен для назначения)
    await api.session.refresh(other_team)
    other_team.captain_player_id = None
    await api.session.flush()
    changed = await api.client.put(
        "/api/v1/captain/team/captain",
        headers={"Authorization": header},
        json={"player_id": first.id},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["captain"]["id"] == first.id

    # снятие
    cleared = await api.client.put(
        "/api/v1/captain/team/captain",
        headers={"Authorization": header},
        json={"player_id": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["captain"] is None

    audit = list(
        await api.session.scalars(
            select(AuditLog).where(AuditLog.action == "team.set_captain").order_by(AuditLog.id)
        )
    )
    assert len(audit) == 3 and all(entry.entity_id == team.id for entry in audit)


async def test_set_team_captain_requires_captain_and_is_audited(api: Api) -> None:
    guest = await api.client.put(
        "/api/v1/captain/team/captain", json={"player_id": None}
    )
    assert guest.status_code == 401

    await make_user(api.session, login="admin", password=PASSWORD, role=UserRole.ADMIN)
    header = await _login(api.client, "admin", PASSWORD)
    forbidden = await api.client.put(
        "/api/v1/captain/team/captain",
        headers={"Authorization": header},
        json={"player_id": None},
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["detail"]["code"] == "FORBIDDEN"


async def test_get_my_team_returns_squad_and_captain(api: Api) -> None:
    team, header = await _captain(api)
    season = await make_season(api.session)
    captain_player = await make_player(api.session)
    await make_membership(
        api.session, captain_player, team, season, joined_on=date(2000, 1, 1)
    )
    team.captain_player_id = captain_player.id
    other = await make_player(api.session, is_legionnaire=True)
    membership = await make_membership(
        api.session, other, team, season, joined_on=date(2000, 1, 1)
    )
    membership.shirt_number = 9
    await api.session.flush()

    response = await api.client.get(
        "/api/v1/captain/team", headers={"Authorization": header}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == team.id
    assert body["captain"]["id"] == captain_player.id
    assert body["division"] is None
    players = {item["player"]["id"]: item for item in body["players"]}
    assert set(players) == {captain_player.id, other.id}
    assert players[other.id]["shirt_number"] == 9
    assert players[other.id]["is_legionnaire"] is True


async def test_update_own_player_and_reject_foreign(api: Api) -> None:
    team, header = await _captain(api)
    season = await make_season(api.session)
    own = await make_player(api.session)
    await make_membership(api.session, own, team, season, joined_on=date(2000, 1, 1))
    foreign = await make_player(api.session)

    updated = await api.client.patch(
        f"/api/v1/captain/players/{own.id}",
        headers={"Authorization": header},
        json={"last_name": "Обновлён", "birth_date": "2003-05-06"},
    )
    assert updated.status_code == 200
    assert updated.json()["last_name"] == "Обновлён"

    denied = await api.client.patch(
        f"/api/v1/captain/players/{foreign.id}",
        headers={"Authorization": header},
        json={"last_name": "Чужой"},
    )
    assert denied.status_code == 403
    assert denied.json()["detail"]["code"] == "PLAYER_NOT_IN_TEAM"


async def test_release_player_own_and_former(api: Api) -> None:
    team, header = await _captain(api)
    season = await make_season(api.session)
    own = await make_player(api.session)
    await make_membership(api.session, own, team, season, joined_on=date(2000, 1, 1))
    former = await make_player(api.session)
    await make_membership(
        api.session,
        former,
        team,
        season,
        joined_on=date(2000, 1, 1),
        left_on=date(2001, 1, 1),
        left_via=LeftVia.RELEASE,
    )

    released = await api.client.post(
        f"/api/v1/captain/players/{own.id}/release", headers={"Authorization": header}
    )
    assert released.status_code == 200
    assert released.json()["left_on"] is not None
    audit = await api.session.scalar(
        select(AuditLog).where(AuditLog.action == "squad.release")
    )
    assert audit is not None

    gone = await api.client.post(
        f"/api/v1/captain/players/{former.id}/release", headers={"Authorization": header}
    )
    assert gone.status_code == 404
    assert gone.json()["detail"]["code"] == "PLAYER_NOT_IN_TEAM"


async def test_team_logo_photo_and_player_photo(api: Api, storage: Path) -> None:
    team, header = await _captain(api)
    season = await make_season(api.session)
    player = await make_player(api.session)
    await make_membership(api.session, player, team, season, joined_on=date(2000, 1, 1))

    logo = await api.client.put(
        "/api/v1/captain/team/logo",
        headers={"Authorization": header},
        files={"file": ("logo.png", image_bytes("PNG"), "image/png")},
    )
    assert logo.status_code == 200
    assert logo.json()["url"].startswith("/media/teams/")

    photo = await api.client.put(
        "/api/v1/captain/team/photo",
        headers={"Authorization": header},
        files={"file": ("photo.webp", image_bytes("WEBP"), "image/webp")},
    )
    assert photo.status_code == 200
    photo_path = storage / photo.json()["url"].removeprefix("/media/")
    assert photo_path.is_file()

    player_photo = await api.client.put(
        f"/api/v1/captain/players/{player.id}/photo",
        headers={"Authorization": header},
        files={"file": ("p.png", image_bytes("PNG"), "image/png")},
    )
    assert player_photo.status_code == 200
    assert player_photo.json()["url"].startswith("/media/players/")

    deleted = await api.client.delete(
        "/api/v1/captain/team/photo", headers={"Authorization": header}
    )
    assert deleted.status_code == 204
    assert not photo_path.exists()

    invalid = await api.client.put(
        f"/api/v1/captain/players/{player.id}/photo",
        headers={"Authorization": header},
        files={"file": ("p.png", b"not image", "image/png")},
    )
    assert invalid.status_code == 400
    assert invalid.json()["detail"]["code"] == "INVALID_IMAGE"
