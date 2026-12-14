"""Панель админа: прямые операции с составами (ТЗ, 6.4, 6.5, 6.8; задача 4.5)."""

from httpx import AsyncClient
from sqlalchemy import select

from app.models import AuditLog, SquadMembership
from app.models.enums import LeftVia, UserRole
from tests.conftest import Api
from tests.factories import make_player, make_season, make_team, make_user

PASSWORD = "admin-secret-1"


async def _login(client: AsyncClient, login: str, password: str) -> str:
    response = await client.post(
        "/api/v1/auth/login", json={"login": login, "password": password}
    )
    assert response.status_code == 200, response.text
    return f"Bearer {response.json()['access_token']}"


async def _admin(api: Api) -> str:
    await make_user(api.session, login="admin", password=PASSWORD, role=UserRole.ADMIN)
    return await _login(api.client, "admin", PASSWORD)


async def test_squads_endpoints_require_admin(api: Api) -> None:
    assert (await api.client.post("/api/v1/admin/squads/add", json={})).status_code == 401

    team = await make_team(api.session)
    await make_user(api.session, login="cap", password=PASSWORD, role=UserRole.CAPTAIN, team=team)
    header = await _login(api.client, "cap", PASSWORD)
    response = await api.client.post(
        "/api/v1/admin/squads/add",
        headers={"Authorization": header},
        json={"player_id": 1, "team_id": team.id},
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN"


async def test_add_transfer_release_undo_and_shirt_number(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session, is_current=True)
    team_from = await make_team(api.session)
    team_to = await make_team(api.session)
    player = await make_player(api.session)

    added = await api.client.post(
        "/api/v1/admin/squads/add",
        headers={"Authorization": header},
        json={"player_id": player.id, "team_id": team_from.id, "shirt_number": 7},
    )
    assert added.status_code == 201
    membership = added.json()
    assert membership["team_id"] == team_from.id
    assert membership["left_on"] is None
    assert membership["shirt_number"] == 7

    number = await api.client.patch(
        f"/api/v1/admin/squads/{membership['id']}",
        headers={"Authorization": header},
        json={"shirt_number": 10},
    )
    assert number.status_code == 200
    assert number.json()["shirt_number"] == 10

    transferred = await api.client.post(
        "/api/v1/admin/squads/transfer",
        headers={"Authorization": header},
        json={"player_id": player.id, "to_team_id": team_to.id},
    )
    assert transferred.status_code == 201
    assert transferred.json()["team_id"] == team_to.id
    old = await api.session.get(SquadMembership, membership["id"])
    assert old.left_on is not None
    assert old.left_via == LeftVia.TRANSFER
    assert old.season_id == season.id

    released = await api.client.post(
        "/api/v1/admin/squads/release",
        headers={"Authorization": header},
        json={"player_id": player.id},
    )
    assert released.status_code == 200
    assert released.json()["left_on"] is not None

    restored = await api.client.post(
        "/api/v1/admin/squads/undo-release",
        headers={"Authorization": header},
        json={"player_id": player.id},
    )
    assert restored.status_code == 200
    assert restored.json()["left_on"] is None
    assert restored.json()["team_id"] == team_to.id

    actions = set(
        await api.session.scalars(
            select(AuditLog.action).where(
                AuditLog.action.in_(
                    ("squad.add", "squad.transfer", "squad.release", "squad.undo_release")
                )
            )
        )
    )
    assert actions == {"squad.add", "squad.transfer", "squad.release", "squad.undo_release"}


async def test_add_legionnaire_respects_limit(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session, is_current=True)
    team = await make_team(api.session)
    legionnaire = await make_player(api.session, is_legionnaire=True)
    newcomer = await make_player(api.session, is_legionnaire=True)

    added = await api.client.post(
        "/api/v1/admin/squads/add",
        headers={"Authorization": header},
        json={"player_id": legionnaire.id, "team_id": team.id},
    )
    assert added.status_code == 201
    assert added.json()["season_id"] == season.id

    response = await api.client.post(
        "/api/v1/admin/squads/add",
        headers={"Authorization": header},
        json={"player_id": newcomer.id, "team_id": team.id},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "LEGIONNAIRE_LIMIT"


async def test_release_player_not_in_team(api: Api) -> None:
    header = await _admin(api)
    player = await make_player(api.session)

    response = await api.client.post(
        "/api/v1/admin/squads/release",
        headers={"Authorization": header},
        json={"player_id": player.id},
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "PLAYER_NOT_IN_TEAM"
