"""Панель капитана: заявки и входящие переходы (ТЗ, 6.1–6.3, 6.8, 6.9; задача 4.10)."""

import io
from datetime import date
from pathlib import Path

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select

from app.core.config import settings
from app.models import SquadApplication, SquadMembership
from app.models.enums import ApplicationStatus, ApplicationType, UserRole
from tests.conftest import Api
from tests.factories import make_membership, make_player, make_season, make_team, make_user

PASSWORD = "captain-secret-1"


def _png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), (10, 200, 10)).save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture
def storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    media, private = tmp_path / "media", tmp_path / "private"
    monkeypatch.setattr(settings, "media_dir", media)
    monkeypatch.setattr(settings, "private_dir", private)
    return private


async def _login(client: AsyncClient, login: str, password: str) -> str:
    response = await client.post(
        "/api/v1/auth/login", json={"login": login, "password": password}
    )
    assert response.status_code == 200, response.text
    return f"Bearer {response.json()['access_token']}"


async def _captain(api: Api, login: str):
    team = await make_team(api.session)
    await make_user(
        api.session, login=login, password=PASSWORD, role=UserRole.CAPTAIN, team=team
    )
    header = await _login(api.client, login, PASSWORD)
    return team, header


async def _future_season(api: Api):
    """Текущий сезон, который ещё не начался: заявки подаются свободно (ТЗ, 6.2)."""
    return await make_season(
        api.session, is_current=True, start_date=date(2999, 1, 1), end_date=date(2999, 6, 30)
    )


async def test_captain_applications_require_captain(api: Api) -> None:
    assert (await api.client.get("/api/v1/captain/applications")).status_code == 401

    await make_user(api.session, login="admin", password=PASSWORD, role=UserRole.ADMIN)
    header = await _login(api.client, "admin", PASSWORD)
    response = await api.client.get(
        "/api/v1/captain/applications", headers={"Authorization": header}
    )
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN"


async def test_submit_new_player_and_cancel(api: Api) -> None:
    season = await _future_season(api)
    team, header = await _captain(api, "cap-a")

    created = await api.client.post(
        "/api/v1/captain/applications",
        headers={"Authorization": header},
        json={"type": "new_player", "last_name": "Новичок", "first_name": "Пётр"},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["type"] == "new_player"
    assert body["status"] == "pending"
    assert body["team"]["id"] == team.id
    assert body["season"]["id"] == season.id

    listed = await api.client.get(
        "/api/v1/captain/applications", headers={"Authorization": header}
    )
    assert listed.json()["total"] == 1

    cancelled = await api.client.post(
        f"/api/v1/captain/applications/{body['id']}/cancel",
        headers={"Authorization": header},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"


async def test_submit_return_and_transfer_window_closed(api: Api) -> None:
    season = await _future_season(api)
    team, header = await _captain(api, "cap-a")
    free_agent = await make_player(api.session)

    returned = await api.client.post(
        "/api/v1/captain/applications",
        headers={"Authorization": header},
        json={"type": "return", "player_id": free_agent.id},
    )
    assert returned.status_code == 201
    assert returned.json()["status"] == "pending"
    assert returned.json()["player"]["id"] == free_agent.id

    # Сезон уже начался и окна нет: заявки подавать нельзя (ТЗ, 6.2)
    season.start_date = date(2000, 1, 1)
    season.end_date = date(2000, 6, 30)
    await api.session.flush()
    closed = await api.client.post(
        "/api/v1/captain/applications",
        headers={"Authorization": header},
        json={"type": "new_player", "last_name": "Поздний", "first_name": "Игрок"},
    )
    assert closed.status_code == 409
    assert closed.json()["detail"]["code"] == "TRANSFER_WINDOW_CLOSED"


async def test_transfer_consent_moves_player(api: Api) -> None:
    season = await _future_season(api)
    team_a, header_a = await _captain(api, "cap-a")
    team_b, header_b = await _captain(api, "cap-b")
    player = await make_player(api.session)
    await make_membership(api.session, player, team_b, season, joined_on=date(2000, 1, 1))

    submitted = await api.client.post(
        "/api/v1/captain/applications",
        headers={"Authorization": header_a},
        json={"type": "transfer", "player_id": player.id},
    )
    assert submitted.status_code == 201, submitted.text
    body = submitted.json()
    assert body["status"] == "awaiting_consent"
    assert body["from_team"]["id"] == team_b.id

    incoming = await api.client.get(
        "/api/v1/captain/transfer-requests", headers={"Authorization": header_b}
    )
    assert incoming.json()["total"] == 1
    assert incoming.json()["items"][0]["id"] == body["id"]

    own_requests = await api.client.get(
        "/api/v1/captain/transfer-requests", headers={"Authorization": header_a}
    )
    assert own_requests.json()["total"] == 0

    consent = await api.client.post(
        f"/api/v1/captain/transfer-requests/{body['id']}/consent",
        headers={"Authorization": header_b},
    )
    assert consent.status_code == 200, consent.text
    assert consent.json()["status"] == "approved"

    active = await api.session.scalar(
        select(SquadMembership).where(
            SquadMembership.player_id == player.id, SquadMembership.left_on.is_(None)
        )
    )
    assert active.team_id == team_a.id


async def test_transfer_decline_and_foreign_cancel(api: Api) -> None:
    season = await _future_season(api)
    team_a, header_a = await _captain(api, "cap-a")
    team_b, header_b = await _captain(api, "cap-b")
    player = await make_player(api.session)
    await make_membership(api.session, player, team_b, season, joined_on=date(2000, 1, 1))

    submitted = await api.client.post(
        "/api/v1/captain/applications",
        headers={"Authorization": header_a},
        json={"type": "transfer", "player_id": player.id},
    )
    application_id = submitted.json()["id"]

    # Согласие даёт только прежняя команда: заявитель получает NOT_SOURCE_TEAM
    not_source = await api.client.post(
        f"/api/v1/captain/transfer-requests/{application_id}/consent",
        headers={"Authorization": header_a},
    )
    assert not_source.status_code == 403
    assert not_source.json()["detail"]["code"] == "NOT_SOURCE_TEAM"

    declined = await api.client.post(
        f"/api/v1/captain/transfer-requests/{application_id}/decline",
        headers={"Authorization": header_b},
        json={"comment": "Игрок нужен команде"},
    )
    assert declined.status_code == 200
    assert declined.json()["status"] == "consent_declined"
    assert declined.json()["consent_comment"] == "Игрок нужен команде"

    # Чужую заявку отменить нельзя (заявку подала команда A, отменяет команда B)
    foreign = await api.client.post(
        f"/api/v1/captain/applications/{application_id}/cancel",
        headers={"Authorization": header_b},
    )
    assert foreign.status_code == 403
    assert foreign.json()["detail"]["code"] == "FORBIDDEN"


async def test_legionnaire_limit_on_application(api: Api) -> None:
    season = await _future_season(api)
    team, header = await _captain(api, "cap-a")
    legionnaire = await make_player(api.session, is_legionnaire=True)
    await make_membership(
        api.session, legionnaire, team, season, joined_on=date(2000, 1, 1)
    )

    response = await api.client.post(
        "/api/v1/captain/applications",
        headers={"Authorization": header},
        json={
            "type": "new_player",
            "last_name": "Легионер",
            "first_name": "Ещё",
            "is_legionnaire": True,
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "LEGIONNAIRE_LIMIT"


async def test_pending_application_conflict(api: Api) -> None:
    season = await _future_season(api)
    team, header = await _captain(api, "cap-a")
    other_team = await make_team(api.session)
    player = await make_player(api.session)
    api.session.add(
        SquadApplication(
            type=ApplicationType.RETURN,
            season_id=season.id,
            team_id=other_team.id,
            player_id=player.id,
            status=ApplicationStatus.PENDING,
        )
    )
    await api.session.flush()

    response = await api.client.post(
        "/api/v1/captain/applications",
        headers={"Authorization": header},
        json={"type": "return", "player_id": player.id},
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "PLAYER_HAS_PENDING_APPLICATION"


async def test_legionnaire_slot_endpoint(api: Api) -> None:
    season = await _future_season(api)
    team, header = await _captain(api, "cap-a")

    free = await api.client.get(
        "/api/v1/captain/team/legionnaire-slot", headers={"Authorization": header}
    )
    assert free.json()["can_apply"] is True

    legionnaire = await make_player(api.session, is_legionnaire=True)
    await make_membership(
        api.session, legionnaire, team, season, joined_on=date(2000, 1, 1)
    )
    busy = await api.client.get(
        "/api/v1/captain/team/legionnaire-slot", headers={"Authorization": header}
    )
    assert busy.json()["has_legionnaire"] is True
    assert busy.json()["can_apply"] is False


async def test_players_search_shows_team_and_legionnaire(api: Api) -> None:
    season = await _future_season(api)
    _team, header = await _captain(api, "cap-a")
    other_team = await make_team(api.session)
    await make_player(api.session, last_name="Свободный", first_name="Агент")
    busy = await make_player(api.session, last_name="Занятый", is_legionnaire=True)
    await make_membership(api.session, busy, other_team, season, joined_on=date(2000, 1, 1))

    free = await api.client.get(
        "/api/v1/captain/players/search",
        headers={"Authorization": header},
        params={"q": "Свободный"},
    )
    assert free.status_code == 200
    assert free.json()["total"] == 1
    assert free.json()["items"][0]["is_free_agent"] is True
    assert free.json()["items"][0]["team"] is None

    taken = await api.client.get(
        "/api/v1/captain/players/search",
        headers={"Authorization": header},
        params={"q": "Занятый"},
    )
    assert taken.json()["items"][0]["is_free_agent"] is False
    assert taken.json()["items"][0]["team"]["id"] == other_team.id
    assert taken.json()["items"][0]["is_legionnaire"] is True


async def test_application_documents(api: Api, storage: Path) -> None:
    season = await _future_season(api)
    team, header = await _captain(api, "cap-a")
    created = await api.client.post(
        "/api/v1/captain/applications",
        headers={"Authorization": header},
        json={"type": "new_player", "last_name": "Скан", "first_name": "Игрок"},
    )
    application_id = created.json()["id"]

    uploaded = await api.client.post(
        f"/api/v1/captain/applications/{application_id}/documents",
        headers={"Authorization": header},
        files={"file": ("scan.pdf", io.BytesIO(b"%PDF-1.7 scan"), "application/pdf")},
    )
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()["id"]
    assert uploaded.json()["original_name"] == "scan.pdf"

    download = await api.client.get(
        f"/api/v1/captain/applications/{application_id}/documents/{document_id}",
        headers={"Authorization": header},
    )
    assert download.status_code == 200
    assert download.content == b"%PDF-1.7 scan"

    # Документ к чужой заявке загрузить нельзя
    other_team = await make_team(api.session)
    foreign = SquadApplication(
        type=ApplicationType.NEW_PLAYER,
        season_id=season.id,
        team_id=other_team.id,
        new_last_name="Чужой",
        new_first_name="Игрок",
        status=ApplicationStatus.PENDING,
    )
    api.session.add(foreign)
    await api.session.flush()
    denied = await api.client.post(
        f"/api/v1/captain/applications/{foreign.id}/documents",
        headers={"Authorization": header},
        files={"file": ("scan.pdf", io.BytesIO(b"%PDF-1.7 x"), "application/pdf")},
    )
    assert denied.status_code == 403


async def test_application_photo_uploaded_as_file_and_removed_on_cancel(
    api: Api, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Фото нового игрока — только файлом; при отмене заявки файл удаляется (задача 4.2)."""
    media, private = tmp_path / "media", tmp_path / "private"
    monkeypatch.setattr(settings, "media_dir", media)
    monkeypatch.setattr(settings, "private_dir", private)
    await _future_season(api)
    _team, header = await _captain(api, "cap-a")

    # Произвольный URL в заявке передать нельзя: поля photo_url в схеме больше нет
    created = await api.client.post(
        "/api/v1/captain/applications",
        headers={"Authorization": header},
        json={
            "type": "new_player",
            "last_name": "Фотов",
            "first_name": "Игрок",
            "photo_url": "http://evil.example/photo.png",
        },
    )
    assert created.status_code == 201, created.text
    application_id = created.json()["id"]
    assert created.json()["new_photo_url"] is None

    uploaded = await api.client.put(
        f"/api/v1/captain/applications/{application_id}/photo",
        headers={"Authorization": header},
        files={"file": ("photo.png", io.BytesIO(_png_bytes()), "image/png")},
    )
    assert uploaded.status_code == 200, uploaded.text
    url = uploaded.json()["url"]
    assert url.startswith("/media/players/")
    saved = media / url[len("/media/") :]
    assert saved.is_file()

    listed = await api.client.get(
        "/api/v1/captain/applications", headers={"Authorization": header}
    )
    assert listed.json()["items"][0]["new_photo_url"] == url

    cancelled = await api.client.post(
        f"/api/v1/captain/applications/{application_id}/cancel",
        headers={"Authorization": header},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["new_photo_url"] is None
    assert not saved.exists()


async def test_application_photo_rejects_foreign_and_not_new_player(
    api: Api, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Фото доступно только своей заявке `new_player` (задача 4.2)."""
    media, private = tmp_path / "media", tmp_path / "private"
    monkeypatch.setattr(settings, "media_dir", media)
    monkeypatch.setattr(settings, "private_dir", private)
    season = await _future_season(api)
    team, header = await _captain(api, "cap-a")
    other_team = await make_team(api.session)
    foreign = SquadApplication(
        type=ApplicationType.NEW_PLAYER,
        season_id=season.id,
        team_id=other_team.id,
        new_last_name="Чужой",
        new_first_name="Игрок",
        status=ApplicationStatus.PENDING,
    )
    free_agent = await make_player(api.session)
    returning = SquadApplication(
        type=ApplicationType.RETURN,
        season_id=season.id,
        team_id=team.id,
        player_id=free_agent.id,
        status=ApplicationStatus.PENDING,
    )
    api.session.add_all([foreign, returning])
    await api.session.flush()

    denied = await api.client.put(
        f"/api/v1/captain/applications/{foreign.id}/photo",
        headers={"Authorization": header},
        files={"file": ("photo.png", io.BytesIO(_png_bytes()), "image/png")},
    )
    assert denied.status_code == 403

    not_new_player = await api.client.put(
        f"/api/v1/captain/applications/{returning.id}/photo",
        headers={"Authorization": header},
        files={"file": ("photo.png", io.BytesIO(_png_bytes()), "image/png")},
    )
    assert not_new_player.status_code == 400
    assert not_new_player.json()["detail"]["code"] == "NOT_A_NEW_PLAYER_APPLICATION"
