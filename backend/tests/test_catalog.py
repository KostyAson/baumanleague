"""Справочники админа: дивизионы, площадки, типы наград (ТЗ, 2.1)."""

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFoundError
from app.models import AuditLog, AwardType, Division, User, Venue
from app.models.enums import UserRole
from app.services import catalog
from tests.factories import (
    make_award_type,
    make_division,
    make_match,
    make_player,
    make_player_award,
    make_season,
    make_team,
    make_tournament,
    make_venue,
)


async def test_create_division(session: AsyncSession) -> None:
    division = await catalog.create_division(session, name="Лига инженеров", level=1)
    assert (division.name, division.level) == ("Лига инженеров", 1)


async def test_create_division_level_must_be_unique(session: AsyncSession) -> None:
    await catalog.create_division(session, name="A", level=1)
    with pytest.raises(AppError) as exc:
        await catalog.create_division(session, name="B", level=1)
    assert exc.value.code == "DIVISION_LEVEL_EXISTS"


async def test_create_division_level_must_be_positive(session: AsyncSession) -> None:
    with pytest.raises(AppError) as exc:
        await catalog.create_division(session, name="A", level=0)
    assert exc.value.code == "VALIDATION_ERROR"


async def test_update_division(session: AsyncSession) -> None:
    division = await catalog.create_division(session, name="A", level=1)
    other = await catalog.create_division(session, name="B", level=2)

    updated = await catalog.update_division(session, division.id, name="Лига инженеров", level=3)
    assert (updated.name, updated.level) == ("Лига инженеров", 3)

    with pytest.raises(AppError) as exc:
        await catalog.update_division(session, division.id, level=other.level)
    assert exc.value.code == "DIVISION_LEVEL_EXISTS"
    # тот же уровень у самого себя — не конфликт
    await catalog.update_division(session, division.id, level=3)
    with pytest.raises(AppError) as exc:
        await catalog.update_division(session, division.id, level=0)
    assert exc.value.code == "VALIDATION_ERROR"


async def test_delete_empty_division(session: AsyncSession) -> None:
    division = await catalog.create_division(session, name="A", level=1)
    await catalog.delete_division(session, division.id)
    assert await session.get(Division, division.id) is None


async def test_delete_division_in_use(session: AsyncSession) -> None:
    season = await make_season(session)
    division = await make_division(session, level=1)
    await make_tournament(session, season, division=division)
    with pytest.raises(AppError) as exc:
        await catalog.delete_division(session, division.id)
    assert exc.value.code == "IN_USE"


async def test_division_not_found(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await catalog.update_division(session, -1, name="A")
    with pytest.raises(NotFoundError):
        await catalog.delete_division(session, -1)


async def test_create_venue(session: AsyncSession) -> None:
    venue = await catalog.create_venue(session, name="Манеж", address="Бауманская 5")
    assert (venue.name, venue.address) == ("Манеж", "Бауманская 5")


async def test_update_venue(session: AsyncSession) -> None:
    venue = await make_venue(session)
    updated = await catalog.update_venue(session, venue.id, name="Новое", address="Новый адрес")
    assert (updated.name, updated.address) == ("Новое", "Новый адрес")


async def test_delete_empty_venue(session: AsyncSession) -> None:
    venue = await make_venue(session)
    await catalog.delete_venue(session, venue.id)
    assert await session.get(Venue, venue.id) is None


async def test_delete_venue_in_use(session: AsyncSession) -> None:
    season = await make_season(session)
    tournament = await make_tournament(session, season)
    home, away = await make_team(session), await make_team(session)
    venue = await make_venue(session)
    await make_match(session, tournament, home, away, venue_id=venue.id)
    with pytest.raises(AppError) as exc:
        await catalog.delete_venue(session, venue.id)
    assert exc.value.code == "IN_USE"


async def test_venue_not_found(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await catalog.update_venue(session, -1, name="A")
    with pytest.raises(NotFoundError):
        await catalog.delete_venue(session, -1)


async def test_create_award_type(session: AsyncSession) -> None:
    award_type = await catalog.create_award_type(session, name="Лучший бомбардир")
    assert award_type.name == "Лучший бомбардир"


async def test_award_type_name_must_be_unique(session: AsyncSession) -> None:
    await catalog.create_award_type(session, name="A")
    with pytest.raises(AppError) as exc:
        await catalog.create_award_type(session, name="A")
    assert exc.value.code == "AWARD_TYPE_EXISTS"


async def test_update_award_type(session: AsyncSession) -> None:
    award_type = await catalog.create_award_type(session, name="A")
    await catalog.create_award_type(session, name="B")
    updated = await catalog.update_award_type(session, award_type.id, name="C")
    assert updated.name == "C"
    with pytest.raises(AppError) as exc:
        await catalog.update_award_type(session, award_type.id, name="B")
    assert exc.value.code == "AWARD_TYPE_EXISTS"


async def test_delete_empty_award_type(session: AsyncSession) -> None:
    award_type = await make_award_type(session)
    await catalog.delete_award_type(session, award_type.id)
    assert await session.get(AwardType, award_type.id) is None


async def test_delete_award_type_in_use(session: AsyncSession) -> None:
    season = await make_season(session)
    player = await make_player(session)
    award_type = await make_award_type(session)
    await make_player_award(session, award_type, season, player)
    with pytest.raises(AppError) as exc:
        await catalog.delete_award_type(session, award_type.id)
    assert exc.value.code == "IN_USE"


async def test_award_type_not_found(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await catalog.update_award_type(session, -1, name="A")
    with pytest.raises(NotFoundError):
        await catalog.delete_award_type(session, -1)


async def test_catalog_actions_are_audited(session: AsyncSession) -> None:
    admin = User(login="adm-catalog", password_hash="x", role=UserRole.ADMIN)
    session.add(admin)
    await session.flush()

    division = await catalog.create_division(session, name="A", level=1, actor_id=admin.id)
    await catalog.update_division(session, division.id, name="B", actor_id=admin.id)
    await catalog.delete_division(session, division.id, actor_id=admin.id)

    venue = await catalog.create_venue(session, name="V", actor_id=admin.id)
    await catalog.update_venue(session, venue.id, address="addr", actor_id=admin.id)
    await catalog.delete_venue(session, venue.id, actor_id=admin.id)

    award_type = await catalog.create_award_type(session, name="T", actor_id=admin.id)
    await catalog.update_award_type(session, award_type.id, name="T2", actor_id=admin.id)
    await catalog.delete_award_type(session, award_type.id, actor_id=admin.id)

    actions = set(
        await session.scalars(select(AuditLog.action).where(AuditLog.user_id == admin.id))
    )
    assert {
        "division.create",
        "division.update",
        "division.delete",
        "venue.create",
        "venue.update",
        "venue.delete",
        "award_type.create",
        "award_type.update",
        "award_type.delete",
    } <= actions