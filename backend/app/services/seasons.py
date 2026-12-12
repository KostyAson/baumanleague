"""Сезоны и трансферные окна (ТЗ, разделы 3.1, 6.2)."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError
from app.models import Season, SquadMembership, TransferWindow
from app.models.enums import JoinedVia, LeftVia
from app.services.audit import log_action


async def get_current_season(session: AsyncSession) -> Season:
    season = await session.scalar(select(Season).where(Season.is_current))
    if season is None:
        raise AppError("NO_CURRENT_SEASON", "Текущий сезон не задан", status_code=409)
    return season


def is_transfer_window_open(season: Season, windows: list[TransferWindow], on: date) -> bool:
    """До начала сезона заявки подаются свободно, дальше — только в трансферное окно."""
    if on < season.start_date:
        return True
    return any(w.starts_on <= on <= w.ends_on for w in windows)


async def ensure_transfer_window_open(
    session: AsyncSession, season: Season, on: date | None = None
) -> None:
    on = on or date.today()
    windows = list(
        await session.scalars(select(TransferWindow).where(TransferWindow.season_id == season.id))
    )
    if not is_transfer_window_open(season, windows, on):
        raise ConflictError("TRANSFER_WINDOW_CLOSED", "Трансферное окно закрыто")


async def get_previous_season(session: AsyncSession, season: Season) -> Season | None:
    """«Прошлый сезон» — сезон, начавшийся непосредственно перед данным (ТЗ, 3.1)."""
    return await session.scalar(
        select(Season)
        .where(Season.start_date < season.start_date)
        .order_by(Season.start_date.desc())
        .limit(1)
    )


async def open_season(
    session: AsyncSession, season_id: int, *, actor_id: int | None
) -> tuple[Season, int]:
    """«Открыть сезон»: делает сезон текущим и переносит активные составы прошлого (ТЗ, 6.7).

    Членства прошлого сезона закрываются датой его окончания (`season_end`), в новом открываются
    новые (`carried_over`). Свободные агенты не переносятся, проверка легионеров не повторяется.
    Возвращает (сезон, число перенесённых игроков).
    """
    season = await session.get(Season, season_id)
    if season is None:
        raise NotFoundError("Сезон не найден", code="SEASON_NOT_FOUND")
    if season.is_current:
        raise ConflictError("SEASON_ALREADY_CURRENT", "Сезон уже текущий")

    previous = await get_previous_season(session, season)
    if previous is not None and previous.end_date > season.start_date:
        raise AppError(
            "SEASONS_OVERLAP", "Прошлый сезон заканчивается позже начала нового"
        )

    # Текущим может быть только один сезон: сначала снимаем отметку с прежнего
    for old in await session.scalars(select(Season).where(Season.is_current)):
        old.is_current = False
    await session.flush()
    season.is_current = True

    carried = 0
    if previous is not None:
        active = (
            await session.scalars(
                select(SquadMembership).where(
                    SquadMembership.season_id == previous.id, SquadMembership.left_on.is_(None)
                )
            )
        ).all()
        for membership in active:
            membership.left_on = previous.end_date
            membership.left_via = LeftVia.SEASON_END
        await session.flush()
        for membership in active:
            session.add(
                SquadMembership(
                    player_id=membership.player_id,
                    team_id=membership.team_id,
                    season_id=season.id,
                    joined_on=season.start_date,
                    joined_via=JoinedVia.CARRIED_OVER,
                    previous_membership_id=membership.id,
                    shirt_number=membership.shirt_number,
                )
            )
        carried = len(active)
    await session.flush()
    await log_action(
        session,
        actor_id,
        "season.open",
        "season",
        season.id,
        {"previous_season_id": previous.id if previous else None, "carried_over": carried},
    )
    return season, carried
