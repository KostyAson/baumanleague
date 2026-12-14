"""Сервис авторизации (ТЗ, разделы 4.1, 11; задача 4.1)."""

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import decode_token, verify_password
from app.models import AuditLog
from app.models.enums import UserRole
from app.services import auth as auth_service
from tests.factories import make_team, make_user


async def test_authenticate_success(session: AsyncSession) -> None:
    user = await make_user(session, login="cap", password="secret-123", role=UserRole.ADMIN)

    found = await auth_service.authenticate(session, "cap", "secret-123")

    assert found.id == user.id


async def test_authenticate_unknown_login(session: AsyncSession) -> None:
    with pytest.raises(AppError) as exc:
        await auth_service.authenticate(session, "nobody", "secret-123")

    assert exc.value.code == "INVALID_CREDENTIALS"
    assert exc.value.status_code == 401


async def test_authenticate_wrong_password(session: AsyncSession) -> None:
    await make_user(session, login="cap", password="secret-123")

    with pytest.raises(AppError) as exc:
        await auth_service.authenticate(session, "cap", "wrong")

    assert exc.value.code == "INVALID_CREDENTIALS"


async def test_authenticate_blocked_account(session: AsyncSession) -> None:
    user = await make_user(session, login="cap", password="secret-123")
    user.is_active = False
    await session.flush()

    with pytest.raises(AppError) as exc:
        await auth_service.authenticate(session, "cap", "secret-123")

    assert exc.value.code == "ACCOUNT_BLOCKED"
    assert exc.value.status_code == 403


async def test_issue_tokens_carry_version_and_type(session: AsyncSession) -> None:
    user = await make_user(session, login="cap", password="secret-123")
    user.token_version = 3
    await session.flush()

    tokens = await _issue(session, user.id)

    access = decode_token(tokens.access_token, "access")
    refresh = decode_token(tokens.refresh_token, "refresh")
    assert access["sub"] == str(user.id) and access["ver"] == 3
    assert refresh["sub"] == str(user.id) and refresh["ver"] == 3
    assert tokens.expires_in == 30 * 60


async def test_change_password_success(session: AsyncSession) -> None:
    user = await make_user(session, login="cap", password="secret-123")
    old_version = user.token_version

    await auth_service.change_password(
        session, user, old_password="secret-123", new_password="new-secret-456", actor_id=user.id
    )

    assert verify_password("new-secret-456", user.password_hash)
    assert not verify_password("secret-123", user.password_hash)
    assert user.token_version == old_version + 1

    log = await session.scalar(
        select(AuditLog).where(
            AuditLog.action == "user.change_password", AuditLog.user_id == user.id
        )
    )
    assert log is not None and log.entity_id == user.id
    # Пароль в аудит не попадает
    assert "new-secret-456" not in str(log.diff)


async def test_change_password_wrong_old(session: AsyncSession) -> None:
    user = await make_user(session, login="cap", password="secret-123")
    old_hash = user.password_hash
    old_version = user.token_version

    with pytest.raises(AppError) as exc:
        await auth_service.change_password(
            session, user, old_password="wrong", new_password="new-secret-456"
        )

    assert exc.value.code == "INVALID_CREDENTIALS"
    assert user.password_hash == old_hash
    assert user.token_version == old_version


async def test_change_password_too_short(session: AsyncSession) -> None:
    user = await make_user(session, login="cap", password="secret-123")

    with pytest.raises(AppError) as exc:
        await auth_service.change_password(
            session, user, old_password="secret-123", new_password="short"
        )

    assert exc.value.code == "VALIDATION_ERROR"
    assert exc.value.status_code == 422
    # пароль остался прежним
    assert verify_password("secret-123", user.password_hash)


async def test_get_user_by_login_and_id(session: AsyncSession) -> None:
    user = await make_user(session, login="cap", password="secret-123")

    assert (await auth_service.get_user_by_login(session, "cap")).id == user.id  # type: ignore[union-attr]
    assert (await auth_service.get_user(session, user.id)).id == user.id  # type: ignore[union-attr]
    assert await auth_service.get_user_by_login(session, "missing") is None
    assert await auth_service.get_user(session, -1) is None


async def _issue(session: AsyncSession, user_id: int) -> auth_service.TokenPair:
    user = await auth_service.get_user(session, user_id)
    assert user is not None
    return auth_service.issue_tokens(user)


async def test_captain_account_has_team(session: AsyncSession) -> None:
    """Аккаунт капитана связан с командой (для зависимости CaptainTeam в 4.9)."""
    team = await make_team(session)
    user = await make_user(session, login="team-cap", password="secret-123", role=UserRole.CAPTAIN, team=team)

    assert user.team_id == team.id
