import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.security import verify_password
from app.models import AuditLog, Team, User
from app.models.enums import UserRole
from app.services import teams as teams_service
from tests.factories import make_membership, make_player, make_season


@pytest.mark.parametrize(
    ("short_name", "expected"),
    [("СМ-7", "sm-7"), ("ИУ 7", "iu-7"), ("RK6", "rk6"), ("  Щит!  ", "schit"), ("???", "team")],
)
def test_slugify_login(short_name: str, expected: str) -> None:
    assert teams_service.slugify_login(short_name) == expected


async def test_create_team_creates_captain_account(session: AsyncSession) -> None:
    created = await teams_service.create_team(session, name="Баумана-7", short_name="СМ7")

    assert created.team.id is not None
    assert created.credentials.login == "team-sm7"
    assert len(created.credentials.password) >= 12
    account = created.account
    assert account.role == UserRole.CAPTAIN
    assert account.team_id == created.team.id
    assert account.is_active
    # пароль хранится только в виде хеша
    assert account.password_hash != created.credentials.password
    assert verify_password(created.credentials.password, account.password_hash)


async def test_login_gets_number_when_taken(session: AsyncSession) -> None:
    first = await teams_service.create_team(session, name="A", short_name="СМ7")
    second = await teams_service.create_team(session, name="B", short_name="sm7")
    third = await teams_service.create_team(session, name="C", short_name="СМ-7")
    assert first.credentials.login == "team-sm7"
    assert second.credentials.login == "team-sm7-2"
    assert third.credentials.login == "team-sm-7"


async def test_create_team_with_captain(session: AsyncSession) -> None:
    player = await make_player(session)
    created = await teams_service.create_team(
        session, name="A", short_name="A", captain_player_id=player.id
    )
    assert created.team.captain_player_id == player.id


async def test_create_team_unknown_captain(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await teams_service.create_team(session, name="A", short_name="A", captain_player_id=-1)


async def test_player_can_captain_only_one_team(session: AsyncSession) -> None:
    player = await make_player(session)
    await teams_service.create_team(session, name="A", short_name="A", captain_player_id=player.id)
    with pytest.raises(AppError) as exc:
        await teams_service.create_team(
            session, name="B", short_name="B", captain_player_id=player.id
        )
    assert exc.value.code == "PLAYER_ALREADY_CAPTAIN"

    other = await teams_service.create_team(session, name="C", short_name="C")
    with pytest.raises(AppError) as exc:
        await teams_service.set_captain(session, other.team.id, player.id)
    assert exc.value.code == "PLAYER_ALREADY_CAPTAIN"


async def test_set_and_clear_captain(session: AsyncSession) -> None:
    p1, p2 = await make_player(session), await make_player(session)
    created = await teams_service.create_team(session, name="A", short_name="A")
    team_id = created.team.id

    team = await teams_service.set_captain(session, team_id, p1.id)
    assert team.captain_player_id == p1.id
    # повторное назначение того же игрока той же команде допустимо
    await teams_service.set_captain(session, team_id, p1.id)
    team = await teams_service.set_captain(session, team_id, p2.id)
    assert team.captain_player_id == p2.id
    # прежний капитан снова свободен для назначения
    other = await teams_service.create_team(session, name="B", short_name="B")
    await teams_service.set_captain(session, other.team.id, p1.id)
    team = await teams_service.set_captain(session, team_id, None)
    assert team.captain_player_id is None



async def test_reset_password_revokes_tokens(session: AsyncSession) -> None:
    created = await teams_service.create_team(session, name="A", short_name="A")
    old_version = created.account.token_version

    creds = await teams_service.reset_team_password(session, created.team.id)

    assert creds.login == created.credentials.login
    assert creds.password != created.credentials.password
    account = await session.get(User, created.account.id)
    assert account is not None
    assert account.token_version == old_version + 1
    assert verify_password(creds.password, account.password_hash)
    assert not verify_password(created.credentials.password, account.password_hash)


async def test_block_and_unblock_account(session: AsyncSession) -> None:
    created = await teams_service.create_team(session, name="A", short_name="A")
    account = await teams_service.set_account_active(session, created.team.id, False)
    assert not account.is_active
    account = await teams_service.set_account_active(session, created.team.id, True)
    assert account.is_active


async def test_actions_are_audited(session: AsyncSession) -> None:
    admin = User(login="adm-audit", password_hash="x", role=UserRole.ADMIN)
    session.add(admin)
    await session.flush()
    created = await teams_service.create_team(session, name="A", short_name="A", actor_id=admin.id)
    await teams_service.reset_team_password(session, created.team.id, actor_id=admin.id)

    actions = set(
        await session.scalars(select(AuditLog.action).where(AuditLog.user_id == admin.id))
    )
    assert {"team.create", "user.create", "user.reset_password"} <= actions
    log = await session.scalar(
        select(AuditLog).where(AuditLog.action == "user.create", AuditLog.user_id == admin.id)
    )
    assert log is not None
    # пароль в аудит не попадает
    assert created.credentials.password not in str(log.diff)


async def test_team_not_found(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await teams_service.reset_team_password(session, -1)
    with pytest.raises(NotFoundError):
        await teams_service.set_captain(session, -1, None)


async def test_update_team_keeps_account_login(session: AsyncSession) -> None:
    created = await teams_service.create_team(session, name="Старое", short_name="OLD")

    team = await teams_service.update_team(
        session, created.team.id, name="Новое", short_name="NEW"
    )

    assert team.name == "Новое" and team.short_name == "NEW"
    # логин аккаунта выводится из короткого названия при создании и не меняется
    account = await session.get(User, created.account.id)
    assert account is not None and account.login == created.credentials.login


async def test_update_team_rejects_empty_name(session: AsyncSession) -> None:
    created = await teams_service.create_team(session, name="A", short_name="A")
    with pytest.raises(AppError) as exc:
        await teams_service.update_team(session, created.team.id, name="   ")
    assert exc.value.code == "VALIDATION_ERROR"


async def test_update_team_is_audited(session: AsyncSession) -> None:
    admin = User(login="adm-team-upd", password_hash="x", role=UserRole.ADMIN)
    session.add(admin)
    await session.flush()
    created = await teams_service.create_team(session, name="A", short_name="A")

    await teams_service.update_team(session, created.team.id, name="B", actor_id=admin.id)

    log = await session.scalar(
        select(AuditLog).where(AuditLog.action == "team.update", AuditLog.user_id == admin.id)
    )
    assert log is not None and log.entity_id == created.team.id
    assert log.diff["name"] == "B"


async def test_update_team_rejects_empty_short_name(session: AsyncSession) -> None:
    created = await teams_service.create_team(session, name="A", short_name="A")
    with pytest.raises(AppError) as exc:
        await teams_service.update_team(session, created.team.id, short_name="  ")
    assert exc.value.code == "VALIDATION_ERROR"


# --- Удаление команды (этап 3 fix_plan: 3.6) -------------------------------------------------


async def test_delete_team_without_history_and_account(session: AsyncSession) -> None:
    created = await teams_service.create_team(session, name="Пустая", short_name="ПУСТ")

    await teams_service.delete_team(session, created.team.id)

    assert await session.get(Team, created.team.id) is None
    assert await session.get(User, created.account.id) is None
    log = await session.scalar(select(AuditLog).where(AuditLog.action == "team.delete"))
    assert log is not None and log.entity_id == created.team.id


async def test_delete_team_rejects_team_with_membership(session: AsyncSession) -> None:
    """Команду с членствами удалить нельзя: `IN_USE` со списком ссылок."""
    from datetime import date

    season = await make_season(session, is_current=True)
    created = await teams_service.create_team(session, name="Занятая", short_name="ЗАН")
    player = await make_player(session)
    await make_membership(session, player, created.team, season, joined_on=date(2026, 2, 1))

    with pytest.raises(ConflictError) as exc:
        await teams_service.delete_team(session, created.team.id)

    assert exc.value.code == "IN_USE"
    assert "членства" in exc.value.message
