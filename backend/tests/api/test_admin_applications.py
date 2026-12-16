"""Панель админа: заявки (ТЗ, 6.1–6.3, 6.9; задача 4.6)."""

import io
from datetime import date
from pathlib import Path

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import AuditLog, SquadApplication, SquadMembership
from app.models.enums import ApplicationStatus, ApplicationType, UserRole
from app.services import files
from tests.conftest import Api
from tests.factories import (
    make_membership,
    make_player,
    make_season,
    make_team,
    make_user,
)

PASSWORD = "admin-secret-1"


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


async def _admin(api: Api) -> str:
    await make_user(api.session, login="admin", password=PASSWORD, role=UserRole.ADMIN)
    return await _login(api.client, "admin", PASSWORD)


async def _new_player_application(
    session: AsyncSession,
    season,
    team,
    *,
    last_name: str = "Новый",
    first_name: str = "Игрок",
    birth_date: date | None = None,
    status: ApplicationStatus = ApplicationStatus.PENDING,
) -> SquadApplication:
    application = SquadApplication(
        type=ApplicationType.NEW_PLAYER,
        season_id=season.id,
        team_id=team.id,
        new_last_name=last_name,
        new_first_name=first_name,
        new_birth_date=birth_date,
        status=status,
    )
    session.add(application)
    await session.flush()
    return application


async def test_applications_endpoints_require_admin(api: Api) -> None:
    assert (await api.client.get("/api/v1/admin/applications")).status_code == 401

    await make_user(api.session, login="ref", password=PASSWORD, role=UserRole.REFEREE)
    header = await _login(api.client, "ref", PASSWORD)
    response = await api.client.get(
        "/api/v1/admin/applications", headers={"Authorization": header}
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN"


async def test_list_applications_filters(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session)
    team1 = await make_team(api.session)
    team2 = await make_team(api.session)
    player = await make_player(api.session)
    await _new_player_application(api.session, season, team1)
    return_app = SquadApplication(
        type=ApplicationType.RETURN,
        season_id=season.id,
        team_id=team2.id,
        player_id=player.id,
        status=ApplicationStatus.PENDING,
    )
    api.session.add(return_app)
    await api.session.flush()

    all_items = await api.client.get(
        "/api/v1/admin/applications", headers={"Authorization": header}
    )
    assert all_items.status_code == 200
    assert all_items.json()["total"] == 2

    only_new = await api.client.get(
        "/api/v1/admin/applications",
        headers={"Authorization": header},
        params={"type": "new_player"},
    )
    assert only_new.json()["total"] == 1
    assert only_new.json()["items"][0]["type"] == "new_player"

async def test_application_detail_shows_duplicates_and_documents(
    api: Api, storage: Path
) -> None:
    header = await _admin(api)
    season = await make_season(api.session)
    team = await make_team(api.session)
    birth = date(2002, 3, 4)
    existing = await make_player(
        api.session, last_name="Дубль", first_name="Игрок", birth_date=birth
    )
    application = await _new_player_application(
        api.session, season, team, last_name="Дубль", first_name="Игрок", birth_date=birth
    )
    document = await files.add_application_document(
        api.session,
        application.id,
        filename="passport.pdf",
        stream=io.BytesIO(b"%PDF-1.4 test"),
    )

    response = await api.client.get(
        f"/api/v1/admin/applications/{application.id}",
        headers={"Authorization": header},
    )

    assert response.status_code == 200
    body = response.json()
    assert [item["id"] for item in body["duplicates"]] == [existing.id]
    assert body["documents"] == [
        {
            "id": document.id,
            "original_name": "passport.pdf",
            "mime_type": "application/pdf",
            "size": len(b"%PDF-1.4 test"),
        }
    ]
    assert body["team"]["id"] == team.id
    assert body["type"] == "new_player"


async def test_approve_new_player_application(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session, is_current=True)
    team = await make_team(api.session)
    application = await _new_player_application(
        api.session, season, team, last_name="Одобренный", first_name="Игрок"
    )

    response = await api.client.post(
        f"/api/v1/admin/applications/{application.id}/approve",
        headers={"Authorization": header},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "approved"
    assert body["player"] is not None
    membership = await api.session.scalar(
        select(SquadMembership).where(SquadMembership.application_id == application.id)
    )
    assert membership is not None
    assert membership.player_id == body["player"]["id"]
    assert membership.team_id == team.id
    actions = set(
        await api.session.scalars(
            select(AuditLog.action).where(
                AuditLog.action.in_(("application.approve", "player.create", "squad.add"))
            )
        )
    )
    assert {"application.approve", "player.create", "squad.add"} <= actions


async def test_reject_application_requires_reason(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session)
    team = await make_team(api.session)
    application = await _new_player_application(api.session, season, team)

    missing = await api.client.post(
        f"/api/v1/admin/applications/{application.id}/reject",
        headers={"Authorization": header},
        json={},
    )
    assert missing.status_code == 422
    assert missing.json()["detail"]["code"] == "VALIDATION_ERROR"

    blank = await api.client.post(
        f"/api/v1/admin/applications/{application.id}/reject",
        headers={"Authorization": header},
        json={"reason": "   "},
    )
    assert blank.status_code == 400
    assert blank.json()["detail"]["code"] == "VALIDATION_ERROR"

    response = await api.client.post(
        f"/api/v1/admin/applications/{application.id}/reject",
        headers={"Authorization": header},
        json={"reason": "Нет документов"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "rejected"
    assert response.json()["reject_reason"] == "Нет документов"


async def test_download_application_document(api: Api, storage: Path) -> None:
    header = await _admin(api)
    season = await make_season(api.session)
    team = await make_team(api.session)
    application = await _new_player_application(api.session, season, team)
    document = await files.add_application_document(
        api.session,
        application.id,
        filename="scan.pdf",
        stream=io.BytesIO(b"%PDF-1.7 scan"),
    )

    response = await api.client.get(
        f"/api/v1/admin/applications/{application.id}/documents/{document.id}",
        headers={"Authorization": header},
    )
    assert response.status_code == 200
    assert response.content == b"%PDF-1.7 scan"
    assert "scan.pdf" in response.headers["content-disposition"]

    foreign = await api.client.get(
        f"/api/v1/admin/applications/{application.id + 1000}/documents/{document.id}",
        headers={"Authorization": header},
    )
    assert foreign.status_code == 404
    assert foreign.json()["detail"]["code"] == "DOCUMENT_NOT_FOUND"

    guest = await api.client.get(
        f"/api/v1/admin/applications/{application.id}/documents/{document.id}"
    )
    assert guest.status_code == 401



# --- Подача, отмена, согласие и отказ за прежнюю команду (этап 3 fix_plan: 3.10, 3.11) ------


async def test_admin_submits_new_player_application_without_window(api: Api) -> None:
    """Админ подаёт заявку за команду без проверки трансферного окна (3.10)."""
    header = await _admin(api)
    # Сезон без трансферных окон: капитану подать нельзя, админу — можно
    season = await make_season(
        api.session, is_current=True, start_date=date(2026, 9, 1), end_date=date(2026, 12, 30)
    )
    team = await make_team(api.session)

    response = await api.client.post(
        "/api/v1/admin/applications",
        headers={"Authorization": header},
        json={
            "team_id": team.id,
            "type": "new_player",
            "last_name": "Админов",
            "first_name": "Новичок",
        },
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["type"] == "new_player"
    assert body["status"] == "pending"
    assert body["team"]["id"] == team.id
    assert body["season"]["id"] == season.id
    audit = await api.session.scalar(
        select(AuditLog).where(AuditLog.action == "application.submit")
    )
    assert audit is not None


async def test_admin_submits_return_application_for_player(api: Api) -> None:
    """Админ подаёт заявку на возвращение существующего свободного агента (3.10)."""
    header = await _admin(api)
    await make_season(
        api.session, is_current=True, start_date=date(2026, 9, 1), end_date=date(2026, 12, 30)
    )
    team = await make_team(api.session)
    player = await make_player(api.session)

    response = await api.client.post(
        "/api/v1/admin/applications",
        headers={"Authorization": header},
        json={"team_id": team.id, "type": "return", "player_id": player.id},
    )

    assert response.status_code == 201, response.text
    assert response.json()["type"] == "return"
    assert response.json()["status"] == "pending"
    assert response.json()["player"]["id"] == player.id


async def test_admin_cancels_any_pending_application(api: Api) -> None:
    """Админ отменяет заявку любой команды, пока нет решения (3.10)."""
    header = await _admin(api)
    season = await make_season(api.session)
    team = await make_team(api.session)
    application = await _new_player_application(api.session, season, team)

    response = await api.client.post(
        f"/api/v1/admin/applications/{application.id}/cancel",
        headers={"Authorization": header},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    decided = await api.client.post(
        f"/api/v1/admin/applications/{application.id}/cancel",
        headers={"Authorization": header},
    )
    assert decided.status_code == 409
    assert decided.json()["detail"]["code"] == "APPLICATION_ALREADY_DECIDED"


async def _transfer_application(api: Api):
    """Заявка на переход игрока из `from_team` в `to_team` (статус `awaiting_consent`)."""
    season = await make_season(api.session, is_current=True)
    from_team = await make_team(api.session)
    to_team = await make_team(api.session)
    player = await make_player(api.session)
    await make_membership(api.session, player, from_team, season)
    application = SquadApplication(
        type=ApplicationType.TRANSFER,
        season_id=season.id,
        team_id=to_team.id,
        player_id=player.id,
        from_team_id=from_team.id,
        status=ApplicationStatus.AWAITING_CONSENT,
    )
    api.session.add(application)
    await api.session.flush()
    return application, player, from_team, to_team


async def test_admin_consent_transfer_moves_player(api: Api) -> None:
    """Согласие админа за прежнюю команду сразу проводит переход (3.11)."""
    header = await _admin(api)
    application, player, _, to_team = await _transfer_application(api)

    response = await api.client.post(
        f"/api/v1/admin/applications/{application.id}/consent",
        headers={"Authorization": header},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "approved"
    assert body["consent_by"] is not None
    assert body["consent_at"] is not None
    membership = await api.session.scalar(
        select(SquadMembership).where(
            SquadMembership.player_id == player.id, SquadMembership.left_on.is_(None)
        )
    )
    assert membership is not None and membership.team_id == to_team.id
    actions = set(
        await api.session.scalars(
            select(AuditLog.action).where(
                AuditLog.action.in_(("application.consent", "squad.transfer"))
            )
        )
    )
    assert {"application.consent", "squad.transfer"} <= actions


async def test_admin_decline_transfer_moves_to_consent_declined(api: Api) -> None:
    """Отказ админа за прежнюю команду переводит заявку в `consent_declined` (3.11)."""
    header = await _admin(api)
    application, player, from_team, to_team = await _transfer_application(api)

    response = await api.client.post(
        f"/api/v1/admin/applications/{application.id}/decline",
        headers={"Authorization": header},
        json={"comment": "Прежняя команда против"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "consent_declined"
    assert body["consent_comment"] == "Прежняя команда против"
    # Игрок остаётся в прежней команде
    membership = await api.session.scalar(
        select(SquadMembership).where(
            SquadMembership.player_id == player.id, SquadMembership.left_on.is_(None)
        )
    )
    assert membership is not None and membership.team_id == from_team.id
    assert to_team.id != membership.team_id
    audit = await api.session.scalar(
        select(AuditLog).where(AuditLog.action == "application.decline")
    )
    assert audit is not None


async def test_admin_consent_not_a_transfer(api: Api) -> None:
    """Согласие и отказ за прежнюю команду — только по заявкам на переход (3.11)."""
    header = await _admin(api)
    season = await make_season(api.session)
    team = await make_team(api.session)
    application = await _new_player_application(api.session, season, team)

    consent = await api.client.post(
        f"/api/v1/admin/applications/{application.id}/consent",
        headers={"Authorization": header},
    )
    decline = await api.client.post(
        f"/api/v1/admin/applications/{application.id}/decline",
        headers={"Authorization": header},
        json={},
    )

    assert consent.status_code == 400
    assert consent.json()["detail"]["code"] == "NOT_A_TRANSFER"
    assert decline.status_code == 400
    assert decline.json()["detail"]["code"] == "NOT_A_TRANSFER"


async def test_admin_uploads_application_photo_and_reject_removes_it(
    api: Api, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Админ загружает фото заявки файлом; при отклонении файл удаляется (задача 4.2)."""
    media, private = tmp_path / "media", tmp_path / "private"
    monkeypatch.setattr(settings, "media_dir", media)
    monkeypatch.setattr(settings, "private_dir", private)
    header = await _admin(api)
    season = await make_season(api.session)
    team = await make_team(api.session)
    application = await _new_player_application(api.session, season, team)

    uploaded = await api.client.put(
        f"/api/v1/admin/applications/{application.id}/photo",
        headers={"Authorization": header},
        files={"file": ("photo.png", io.BytesIO(_png_bytes()), "image/png")},
    )
    assert uploaded.status_code == 200, uploaded.text
    url = uploaded.json()["url"]
    assert url.startswith("/media/players/")
    saved = media / url[len("/media/") :]
    assert saved.is_file()

    detail = await api.client.get(
        f"/api/v1/admin/applications/{application.id}", headers={"Authorization": header}
    )
    assert detail.json()["new_photo_url"] == url

    rejected = await api.client.post(
        f"/api/v1/admin/applications/{application.id}/reject",
        headers={"Authorization": header},
        json={"reason": "Нет документов"},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["new_photo_url"] is None
    assert not saved.exists()
