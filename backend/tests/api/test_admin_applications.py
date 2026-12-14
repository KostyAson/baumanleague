"""Панель админа: заявки (ТЗ, 6.1–6.3, 6.9; задача 4.6)."""

import io
from datetime import date
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import AuditLog, SquadApplication, SquadMembership
from app.models.enums import ApplicationStatus, ApplicationType, UserRole
from app.services import files
from tests.conftest import Api
from tests.factories import make_player, make_season, make_team, make_user

PASSWORD = "admin-secret-1"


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

