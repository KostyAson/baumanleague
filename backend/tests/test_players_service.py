"""Правка данных игроков и команд, номер в заявке (ТЗ, разделы 4.3, 5 п. 7, 6.2)."""

from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.models import AuditLog, Player, Season, Team
from app.services import players
from app.services.legionnaires import set_legionnaire
from tests.factories import make_membership, make_player, make_season, make_team, make_user


@pytest.fixture
async def season(session: AsyncSession) -> Season:
    return await make_season(
        session, year=2026, start_date=date(2026, 9, 1), end_date=date(2026, 12, 30), is_current=True
    )


async def member(session: AsyncSession, team: Team, season: Season, **kw):
    player = await make_player(session, **kw)
    membership = await make_membership(
        session, player, team, season, joined_on=date(2026, 9, 1)
    )
    return player, membership


# --- update_player (4.3) -----------------------------------------------------------------------


async def test_team_edits_player_of_its_roster(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    player, _ = await member(session, team, season)

    updated = await players.update_player(
        session,
        player.id,
        {"last_name": "  Новый  ", "first_name": "Имя", "birth_date": date(2003, 4, 5)},
        team_id=team.id,
    )

    assert updated.last_name == "Новый"  # пробелы обрезаны
    assert updated.first_name == "Имя"
    assert updated.birth_date == date(2003, 4, 5)


async def test_team_cannot_edit_foreign_player(session: AsyncSession, season: Season) -> None:
    team, other = await make_team(session), await make_team(session)
    player, _ = await member(session, team, season)

    with pytest.raises(PermissionDeniedError) as exc:
        await players.update_player(session, player.id, {"last_name": "Чужой"}, team_id=other.id)

    assert exc.value.code == "PLAYER_NOT_IN_TEAM"
    assert player.last_name != "Чужой"


async def test_team_cannot_edit_free_agent(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    free = await make_player(session)

    with pytest.raises(PermissionDeniedError) as exc:
        await players.update_player(session, free.id, {"last_name": "X"}, team_id=team.id)

    assert exc.value.code == "PLAYER_NOT_IN_TEAM"


async def test_admin_edits_any_player(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    player, _ = await member(session, team, season)

    updated = await players.update_player(session, player.id, {"middle_name": "Петрович"})

    assert updated.middle_name == "Петрович"


async def test_update_player_forbids_is_legionnaire(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    player, _ = await member(session, team, season)

    with pytest.raises(AppError) as exc:
        await players.update_player(session, player.id, {"is_legionnaire": True}, team_id=team.id)

    assert exc.value.code == "VALIDATION_ERROR"
    assert not player.is_legionnaire


async def test_is_legionnaire_changes_only_via_set_legionnaire(
    session: AsyncSession, season: Season
) -> None:
    team = await make_team(session)
    player, _ = await member(session, team, season)
    await set_legionnaire(session, player.id, True, actor_id=None)
    assert player.is_legionnaire

    # через update_player флаг ни выставить, ни снять нельзя
    with pytest.raises(AppError) as exc:
        await players.update_player(session, player.id, {"is_legionnaire": False})
    assert exc.value.code == "VALIDATION_ERROR"
    assert player.is_legionnaire


async def test_update_player_rejects_unknown_fields(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    player, _ = await member(session, team, season)

    with pytest.raises(AppError) as exc:
        await players.update_player(session, player.id, {"photo_url": "x"}, team_id=team.id)

    assert exc.value.code == "VALIDATION_ERROR"


async def test_update_player_requires_non_empty_name(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    player, _ = await member(session, team, season)

    with pytest.raises(AppError) as exc:
        await players.update_player(session, player.id, {"last_name": "   "}, team_id=team.id)

    assert exc.value.code == "VALIDATION_ERROR"


async def test_update_player_not_found(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await players.update_player(session, -1, {"last_name": "X"})


async def test_update_player_is_audited(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    player, _ = await member(session, team, season)
    admin = await make_user(session)

    await players.update_player(session, player.id, {"last_name": "Ауд"}, actor_id=admin.id)

    log = await session.scalar(
        select(AuditLog).where(AuditLog.action == "player.update", AuditLog.user_id == admin.id)
    )
    assert log is not None and log.entity_id == player.id
    assert log.diff["last_name"] == "Ауд"


# --- create_player админом (6.2) ---------------------------------------------------------------


async def test_create_player_admin_without_duplicates(session: AsyncSession) -> None:
    created = await players.create_player(session, last_name="Новый", first_name="Игрок")

    assert created.player.id is not None
    assert created.duplicates == []


async def test_create_player_admin_returns_duplicates(session: AsyncSession) -> None:
    existing = await make_player(
        session, last_name="Иванов", first_name="Иван", birth_date=date(2002, 2, 2)
    )

    created = await players.create_player(
        session, last_name="Иванов", first_name="Иван", birth_date=date(2002, 2, 2)
    )

    # создание не блокируется, но дубли возвращаются админу
    assert created.player.id != existing.id
    assert [duplicate.id for duplicate in created.duplicates] == [existing.id]


async def test_create_player_is_audited_with_duplicates(session: AsyncSession) -> None:
    existing = await make_player(
        session, last_name="Иванов", first_name="Иван", birth_date=date(2002, 2, 2)
    )
    admin = await make_user(session)

    created = await players.create_player(
        session,
        last_name="Иванов",
        first_name="Иван",
        birth_date=date(2002, 2, 2),
        actor_id=admin.id,
    )

    log = await session.scalar(
        select(AuditLog).where(AuditLog.action == "player.create", AuditLog.user_id == admin.id)
    )
    assert log is not None and log.entity_id == created.player.id
    assert log.diff["duplicates"] == [existing.id]


async def test_get_player_not_found(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await players.get_player(session, -1)


# --- set_shirt_number (5, п. 7) -----------------------------------------------------------------


async def test_set_shirt_number(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    _, membership = await member(session, team, season)

    assert (await players.set_shirt_number(session, membership.id, 10)).shirt_number == 10
    # None очищает номер
    assert (await players.set_shirt_number(session, membership.id, None)).shirt_number is None


async def test_set_shirt_number_out_of_range(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    _, membership = await member(session, team, season)

    for bad in (-1, 1000):
        with pytest.raises(AppError) as exc:
            await players.set_shirt_number(session, membership.id, bad)
        assert exc.value.code == "VALIDATION_ERROR"


async def test_set_shirt_number_membership_not_found(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await players.set_shirt_number(session, -1, 5)


async def test_set_shirt_number_is_audited(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    _, membership = await member(session, team, season)
    admin = await make_user(session)

    await players.set_shirt_number(session, membership.id, 7, actor_id=admin.id)

    log = await session.scalar(
        select(AuditLog).where(
            AuditLog.action == "squad.set_shirt_number", AuditLog.user_id == admin.id
        )
    )
    assert log is not None and log.entity_id == membership.id
    assert log.diff == {"from": None, "to": 7}


async def test_create_player_duplicate_matches_middle_name(session: AsyncSession) -> None:
    existing = await make_player(
        session, last_name="Иванов", first_name="Иван", birth_date=date(2002, 2, 2)
    )

    created = await players.create_player(
        session,
        last_name="Иванов",
        first_name="Иван",
        middle_name="Петрович",
        birth_date=date(2002, 2, 2),
    )

    assert [duplicate.id for duplicate in created.duplicates] == [existing.id]


async def test_update_player_rejects_bad_birth_date(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    player, _ = await member(session, team, season)

    with pytest.raises(AppError) as exc:
        await players.update_player(
            session, player.id, {"birth_date": "не дата"}, team_id=team.id
        )

    assert exc.value.code == "VALIDATION_ERROR"


# --- Удаление игрока (этап 3 fix_plan: 3.7) --------------------------------------------------


async def test_delete_player_clears_captain_and_returns_photo(
    session: AsyncSession, season: Season
) -> None:
    team = await make_team(session)
    player = await make_player(session)
    player.photo_url = "/media/players/photo.jpg"
    team.captain_player_id = player.id
    await session.flush()

    photo = await players.delete_player(session, player.id)

    assert photo == "/media/players/photo.jpg"
    assert await session.get(Player, player.id) is None
    await session.refresh(team)
    assert team.captain_player_id is None
    log = await session.scalar(select(AuditLog).where(AuditLog.action == "player.delete"))
    assert log is not None and log.entity_id == player.id


async def test_delete_player_rejects_player_with_membership(
    session: AsyncSession, season: Season
) -> None:
    team = await make_team(session)
    player, _ = await member(session, team, season)

    with pytest.raises(ConflictError) as exc:
        await players.delete_player(session, player.id)

    assert exc.value.code == "IN_USE"
    assert "членства" in exc.value.message
