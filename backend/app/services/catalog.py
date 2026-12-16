"""Справочники админа: дивизионы, площадки, типы наград (ТЗ, разделы 2, 9, 2.1).

Сервисы делают flush, но не commit. Удаление запрещено, если на запись есть ссылки (`IN_USE`).
Каждое изменение пишется в аудит.
"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError
from app.models import AwardType, Division, Match, PlayerAward, Tournament, Venue
from app.services.audit import log_action

# Отличает «аргумент не передан» от «передан None» при частичной правке (например, снятие адреса).
_UNSET: object = object()


# --- Дивизионы (ТЗ, 3.3) ----------------------------------------------------------------------


async def get_division(session: AsyncSession, division_id: int) -> Division:
    division = await session.get(Division, division_id)
    if division is None:
        raise NotFoundError("Дивизион не найден", code="DIVISION_NOT_FOUND")
    return division


async def list_divisions(
    session: AsyncSession, *, limit: int = 20, offset: int = 0
) -> tuple[list[Division], int]:
    """Список дивизионов для панели админа (ТЗ, 3.3): по уровню, с пагинацией."""
    items = list(
        await session.scalars(
            select(Division).order_by(Division.level, Division.id).limit(limit).offset(offset)
        )
    )
    total = await session.scalar(select(func.count()).select_from(Division))
    return items, total or 0


def _ensure_level(level: int) -> None:
    if level < 1:
        raise AppError("VALIDATION_ERROR", "Уровень дивизиона должен быть не меньше 1")


async def _ensure_level_free(session: AsyncSession, level: int, *, exclude_id: int | None = None) -> None:
    query = select(Division.id).where(Division.level == level)
    if exclude_id is not None:
        query = query.where(Division.id != exclude_id)
    if await session.scalar(query.limit(1)) is not None:
        raise ConflictError("DIVISION_LEVEL_EXISTS", "Дивизион с таким уровнем уже существует")


async def create_division(
    session: AsyncSession, *, name: str, level: int, actor_id: int | None = None
) -> Division:
    _ensure_level(level)
    await _ensure_level_free(session, level)
    division = Division(name=name, level=level)
    session.add(division)
    await session.flush()
    await log_action(
        session, actor_id, "division.create", "division", division.id, {"name": name, "level": level}
    )
    return division


async def update_division(
    session: AsyncSession,
    division_id: int,
    *,
    name: str | None = None,
    level: int | None = None,
    actor_id: int | None = None,
) -> Division:
    division = await get_division(session, division_id)
    diff: dict = {}
    if level is not None:
        _ensure_level(level)
        await _ensure_level_free(session, level, exclude_id=division.id)
        division.level = level
        diff["level"] = level
    if name is not None:
        division.name = name
        diff["name"] = name
    await session.flush()
    await log_action(session, actor_id, "division.update", "division", division.id, diff)
    return division


async def delete_division(
    session: AsyncSession, division_id: int, *, actor_id: int | None = None
) -> None:
    """Удаление дивизиона. Запрещено, если он используется в турнирах (ТЗ, 2.1)."""
    division = await get_division(session, division_id)
    if (
        await session.scalar(
            select(Tournament.id).where(Tournament.division_id == division.id).limit(1)
        )
        is not None
    ):
        raise ConflictError("IN_USE", "Дивизион используется в турнирах")
    name = division.name
    await session.delete(division)
    await session.flush()
    await log_action(session, actor_id, "division.delete", "division", division_id, {"name": name})


# --- Площадки (ТЗ, 3.7) -----------------------------------------------------------------------


async def get_venue(session: AsyncSession, venue_id: int) -> Venue:
    venue = await session.get(Venue, venue_id)
    if venue is None:
        raise NotFoundError("Площадка не найдена", code="VENUE_NOT_FOUND")
    return venue


async def list_venues(
    session: AsyncSession, *, limit: int = 20, offset: int = 0
) -> tuple[list[Venue], int]:
    """Список площадок для панели админа (ТЗ, 3.7): по названию, с пагинацией."""
    items = list(
        await session.scalars(
            select(Venue).order_by(func.lower(Venue.name), Venue.id).limit(limit).offset(offset)
        )
    )
    total = await session.scalar(select(func.count()).select_from(Venue))
    return items, total or 0


async def create_venue(
    session: AsyncSession,
    *,
    name: str,
    address: str | None = None,
    external_id: str | None = None,
    actor_id: int | None = None,
) -> Venue:
    venue = Venue(name=name, address=address, external_id=external_id)
    session.add(venue)
    await session.flush()
    await log_action(
        session, actor_id, "venue.create", "venue", venue.id, {"name": name, "address": address}
    )
    return venue


async def update_venue(
    session: AsyncSession,
    venue_id: int,
    *,
    name: str | None = None,
    address: object = _UNSET,
    actor_id: int | None = None,
) -> Venue:
    """Правка площадки: название и адрес (ТЗ, 3.7). `address = None` очищает адрес."""
    venue = await get_venue(session, venue_id)
    diff: dict = {}
    if name is not None:
        venue.name = name
        diff["name"] = name
    if address is not _UNSET:
        venue.address = address.strip() if isinstance(address, str) and address.strip() else None
        diff["address"] = venue.address
    await session.flush()
    if diff:
        await log_action(session, actor_id, "venue.update", "venue", venue.id, diff)
    return venue


async def delete_venue(
    session: AsyncSession, venue_id: int, *, actor_id: int | None = None
) -> None:
    """Удаление площадки. Запрещено, если она используется в матчах (ТЗ, 2.1)."""
    venue = await get_venue(session, venue_id)
    if (
        await session.scalar(select(Match.id).where(Match.venue_id == venue.id).limit(1))
        is not None
    ):
        raise ConflictError("IN_USE", "Площадка используется в матчах")
    name = venue.name
    await session.delete(venue)
    await session.flush()
    await log_action(session, actor_id, "venue.delete", "venue", venue_id, {"name": name})


# --- Типы наград (ТЗ, 7) ----------------------------------------------------------------------


async def get_award_type(session: AsyncSession, award_type_id: int) -> AwardType:
    award_type = await session.get(AwardType, award_type_id)
    if award_type is None:
        raise NotFoundError("Тип награды не найден", code="AWARD_TYPE_NOT_FOUND")
    return award_type


async def list_award_types(
    session: AsyncSession, *, limit: int = 20, offset: int = 0
) -> tuple[list[AwardType], int]:
    """Список типов наград для панели админа (ТЗ, 7): по названию, с пагинацией."""
    items = list(
        await session.scalars(
            select(AwardType)
            .order_by(func.lower(AwardType.name), AwardType.id)
            .limit(limit)
            .offset(offset)
        )
    )
    total = await session.scalar(select(func.count()).select_from(AwardType))
    return items, total or 0


async def _ensure_award_type_name_free(
    session: AsyncSession, name: str, *, exclude_id: int | None = None
) -> None:
    query = select(AwardType.id).where(AwardType.name == name)
    if exclude_id is not None:
        query = query.where(AwardType.id != exclude_id)
    if await session.scalar(query.limit(1)) is not None:
        raise ConflictError("AWARD_TYPE_EXISTS", "Тип награды с таким названием уже существует")


async def create_award_type(
    session: AsyncSession, *, name: str, actor_id: int | None = None
) -> AwardType:
    await _ensure_award_type_name_free(session, name)
    award_type = AwardType(name=name)
    session.add(award_type)
    await session.flush()
    await log_action(
        session, actor_id, "award_type.create", "award_type", award_type.id, {"name": name}
    )
    return award_type


async def update_award_type(
    session: AsyncSession, award_type_id: int, *, name: str, actor_id: int | None = None
) -> AwardType:
    award_type = await get_award_type(session, award_type_id)
    await _ensure_award_type_name_free(session, name, exclude_id=award_type.id)
    award_type.name = name
    await session.flush()
    await log_action(
        session, actor_id, "award_type.update", "award_type", award_type.id, {"name": name}
    )
    return award_type


async def delete_award_type(
    session: AsyncSession, award_type_id: int, *, actor_id: int | None = None
) -> None:
    """Удаление типа награды. Запрещено, если он используется в наградах игроков (ТЗ, 2.1)."""
    award_type = await get_award_type(session, award_type_id)
    if (
        await session.scalar(
            select(PlayerAward.id).where(PlayerAward.award_type_id == award_type.id).limit(1)
        )
        is not None
    ):
        raise ConflictError("IN_USE", "Тип награды используется в наградах игроков")
    name = award_type.name
    await session.delete(award_type)
    await session.flush()
    await log_action(
        session, actor_id, "award_type.delete", "award_type", award_type_id, {"name": name}
    )