"""Сервис аккаунтов судей и админов (ТЗ, 4.3; задача 4.2)."""

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.security import verify_password
from app.models import AuditLog, MatchReferee, User
from app.models.enums import UserRole
from app.services import users as users_service
from tests.factories import (
    make_match,
    make_season,
    make_team,
    make_tournament,
    make_user,
)


async def test_create_user_returns_password_and_hashes_it(session: AsyncSession) -> None:
    created = await users_service.create_user(
        session, login="ref1", role=UserRole.REFEREE, full_name="Судья Один"
    )

    assert created.user.login == "ref1"
    assert created.user.role == UserRole.REFEREE
    assert created.user.full_name == "Судья Один"
    assert created.user.is_active is True
    assert created.user.team_id is None
    assert len(created.password) >= 12
    assert verify_password(created.password, created.user.password_hash)


async def test_create_user_duplicate_login(session: AsyncSession) -> None:
    await users_service.create_user(session, login="adm", role=UserRole.ADMIN)

    with pytest.raises(AppError) as exc:
        await users_service.create_user(session, login="adm", role=UserRole.REFEREE)

    assert exc.value.code == "LOGIN_EXISTS"


async def test_create_user_rejects_captain_role(session: AsyncSession) -> None:
    with pytest.raises(AppError) as exc:
        await users_service.create_user(session, login="cap", role=UserRole.CAPTAIN)

    assert exc.value.code == "VALIDATION_ERROR"


async def test_create_user_rejects_blank_login(session: AsyncSession) -> None:
    with pytest.raises(AppError) as exc:
        await users_service.create_user(session, login="   ", role=UserRole.ADMIN)

    assert exc.value.code == "VALIDATION_ERROR"


async def test_create_user_writes_audit_without_password(session: AsyncSession) -> None:
    admin = await make_user(session, login="boss", role=UserRole.ADMIN)

    created = await users_service.create_user(
        session, login="ref", role=UserRole.REFEREE, actor_id=admin.id
    )

    log = await session.scalar(
        select(AuditLog).where(
            AuditLog.action == "user.create", AuditLog.entity_id == created.user.id
        )
    )
    assert log is not None and log.user_id == admin.id
    assert created.password not in str(log.diff)


async def test_list_users_excludes_captains(session: AsyncSession) -> None:
    await make_user(session, login="adm1", role=UserRole.ADMIN)
    await make_user(session, login="ref1", role=UserRole.REFEREE)
    team = await make_team(session)
    await make_user(session, login="team-cap", role=UserRole.CAPTAIN, team=team)

    items, total = await users_service.list_users(session)

    assert total == 2
    assert {user.login for user in items} == {"adm1", "ref1"}


async def test_list_users_filters_and_search(session: AsyncSession) -> None:
    await make_user(session, login="adm1", role=UserRole.ADMIN, full_name="Иван Админ")
    await make_user(session, login="ref1", role=UserRole.REFEREE, full_name="Пётр Судья")
    await make_user(session, login="ref2", role=UserRole.REFEREE)

    refs, total = await users_service.list_users(session, role=UserRole.REFEREE)
    assert total == 2 and {user.login for user in refs} == {"ref1", "ref2"}

    by_name, total = await users_service.list_users(session, search="админ")
    assert total == 1 and by_name[0].login == "adm1"

    by_login, total = await users_service.list_users(session, search="ref")
    assert total == 2


async def test_list_users_pagination(session: AsyncSession) -> None:
    for index in range(5):
        await make_user(session, login=f"adm{index}", role=UserRole.ADMIN)

    items, total = await users_service.list_users(session, limit=2, offset=1)

    assert total == 5 and len(items) == 2


async def test_get_staff_user_rejects_captain(session: AsyncSession) -> None:
    team = await make_team(session)
    captain = await make_user(session, login="team-cap", role=UserRole.CAPTAIN, team=team)

    with pytest.raises(NotFoundError) as exc:
        await users_service.get_staff_user(session, captain.id)

    assert exc.value.code == "USER_NOT_FOUND"


async def test_get_staff_user_missing(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await users_service.get_staff_user(session, -1)


async def test_update_user_full_name_and_block(session: AsyncSession) -> None:
    user = await make_user(session, login="ref", role=UserRole.REFEREE, full_name="Старое")

    updated = await users_service.update_user(session, user.id, full_name="Новое", is_active=False)

    assert updated.full_name == "Новое" and updated.is_active is False
    logs = list(await session.scalars(select(AuditLog).where(AuditLog.entity_id == user.id)))
    assert [log.action for log in logs] == ["user.update"]
    assert logs[0].diff == {"full_name": "Новое", "is_active": False}


async def test_update_user_clears_full_name(session: AsyncSession) -> None:
    user = await make_user(session, login="ref", role=UserRole.REFEREE, full_name="Имя")

    updated = await users_service.update_user(session, user.id, full_name=None)

    assert updated.full_name is None


async def test_update_user_unblock(session: AsyncSession) -> None:
    user = await make_user(session, login="ref", role=UserRole.REFEREE)
    user.is_active = False
    await session.flush()

    updated = await users_service.update_user(session, user.id, is_active=True)

    assert updated.is_active is True
    action = await session.scalar(select(AuditLog.action).where(AuditLog.entity_id == user.id))
    assert action == "user.unblock"


async def test_update_user_without_changes_has_no_audit(session: AsyncSession) -> None:
    user = await make_user(session, login="ref", role=UserRole.REFEREE, full_name="Имя")

    await users_service.update_user(session, user.id, full_name="Имя")

    logs = list(await session.scalars(select(AuditLog).where(AuditLog.entity_id == user.id)))
    assert logs == []


async def test_reset_user_password(session: AsyncSession) -> None:
    user = await make_user(session, login="ref", role=UserRole.REFEREE, password="old-password")
    old_version = user.token_version

    result = await users_service.reset_user_password(session, user.id)

    assert result.login == "ref"
    assert verify_password(result.password, user.password_hash)
    assert not verify_password("old-password", user.password_hash)
    assert user.token_version == old_version + 1


async def test_reset_user_password_rejects_captain(session: AsyncSession) -> None:
    team = await make_team(session)
    captain = await make_user(session, login="team-cap", role=UserRole.CAPTAIN, team=team)

    with pytest.raises(NotFoundError):
        await users_service.reset_user_password(session, captain.id)


# --- Удаление штатного аккаунта (этап 3 fix_plan: 3.9) ---------------------------------------


async def test_delete_user_removes_staff_account(session: AsyncSession) -> None:
    user = await make_user(session, login="ref-del", role=UserRole.REFEREE)

    await users_service.delete_user(session, user.id)

    assert await session.get(User, user.id) is None
    log = await session.scalar(select(AuditLog).where(AuditLog.action == "user.delete"))
    assert log is not None and log.entity_id == user.id


async def test_delete_user_rejects_self_and_assigned_referee(session: AsyncSession) -> None:
    admin = await make_user(session, login="adm-del", role=UserRole.ADMIN)
    referee = await make_user(session, login="ref-busy", role=UserRole.REFEREE)
    season = await make_season(session)
    tournament = await make_tournament(session, season)
    home, away = await make_team(session), await make_team(session)
    match = await make_match(session, tournament, home, away)
    session.add(MatchReferee(match_id=match.id, user_id=referee.id))
    await session.flush()

    with pytest.raises(ConflictError) as self_exc:
        await users_service.delete_user(session, admin.id, actor_id=admin.id)
    assert self_exc.value.code == "CANNOT_DELETE_SELF"

    with pytest.raises(ConflictError) as ref_exc:
        await users_service.delete_user(session, referee.id, actor_id=admin.id)
    assert ref_exc.value.code == "USER_ASSIGNED_AS_REFEREE"
