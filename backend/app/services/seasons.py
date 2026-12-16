"""Сезоны и трансферные окна (ТЗ, разделы 3.1, 6.2)."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError
from app.models import (
    PlayerAward,
    Season,
    SquadApplication,
    SquadMembership,
    Tournament,
    TransferWindow,
)
from app.models.enums import JoinedVia, LeftVia, SeasonHalf
from app.services.audit import log_action


async def get_current_season(session: AsyncSession) -> Season:
    season = await session.scalar(select(Season).where(Season.is_current))
    if season is None:
        raise AppError("NO_CURRENT_SEASON", "Текущий сезон не задан", status_code=409)
    return season


async def get_season(session: AsyncSession, season_id: int) -> Season:
    season = await session.get(Season, season_id)
    if season is None:
        raise NotFoundError("Сезон не найден", code="SEASON_NOT_FOUND")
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
    season = await get_season(session, season_id)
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
        # Отложенный импорт: squads импортирует seasons на уровне модуля (цикла не будет).
        from app.services.squads import close_membership

        active = (
            await session.scalars(
                select(SquadMembership).where(
                    SquadMembership.season_id == previous.id, SquadMembership.left_on.is_(None)
                )
            )
        ).all()
        for membership in active:
            # Членство могло начаться позже конца сезона (например, заявка проведена задним
            # числом): дата ухода не раньше даты прихода — иначе получился бы пустой период.
            close_membership(membership, previous.end_date, LeftVia.SEASON_END)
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


# --- CRUD сезонов (ТЗ, 2.1) -------------------------------------------------------------------


def default_season_name(year: int, half: SeasonHalf) -> str:
    """«Весна 2026» / «Осень 2026» — имя сезона по умолчанию (ТЗ, раздел 2)."""
    half_name = "Весна" if half == SeasonHalf.SPRING else "Осень"
    return f"{half_name} {year}"


def _ensure_season_dates(start_date: date, end_date: date) -> None:
    if end_date <= start_date:
        raise AppError("VALIDATION_ERROR", "Дата окончания сезона должна быть позже даты начала")


async def _find_season(
    session: AsyncSession, year: int, half: SeasonHalf, *, exclude_id: int | None = None
) -> Season | None:
    query = select(Season).where(Season.year == year, Season.half == half)
    if exclude_id is not None:
        query = query.where(Season.id != exclude_id)
    return await session.scalar(query)


async def create_season(
    session: AsyncSession,
    *,
    year: int,
    half: SeasonHalf,
    start_date: date,
    end_date: date,
    name: str | None = None,
    external_id: str | None = None,
    actor_id: int | None = None,
) -> Season:
    """Создание сезона. Имя по умолчанию строится из года и половины («Весна 2026»)."""
    _ensure_season_dates(start_date, end_date)
    if await _find_season(session, year, half) is not None:
        raise ConflictError(
            "SEASON_EXISTS", f"Сезон «{default_season_name(year, half)}» уже существует"
        )
    season = Season(
        year=year,
        half=half,
        name=name or default_season_name(year, half),
        start_date=start_date,
        end_date=end_date,
        external_id=external_id,
    )
    session.add(season)
    await session.flush()
    await log_action(
        session,
        actor_id,
        "season.create",
        "season",
        season.id,
        {"year": year, "half": half.value, "name": season.name},
    )
    return season


async def update_season(
    session: AsyncSession,
    season_id: int,
    *,
    year: int | None = None,
    half: SeasonHalf | None = None,
    name: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    actor_id: int | None = None,
) -> Season:
    """Правка сезона. При смене года или половины имя пересобирается, если не задано явно."""
    season = await get_season(session, season_id)
    new_year = season.year if year is None else year
    new_half = season.half if half is None else half
    if (new_year, new_half) != (season.year, season.half):
        if await _find_season(session, new_year, new_half, exclude_id=season.id) is not None:
            raise ConflictError(
                "SEASON_EXISTS", f"Сезон «{default_season_name(new_year, new_half)}» уже существует"
            )
    new_start = season.start_date if start_date is None else start_date
    new_end = season.end_date if end_date is None else end_date
    _ensure_season_dates(new_start, new_end)

    if name is None and (new_year, new_half) != (season.year, season.half):
        name = default_season_name(new_year, new_half)
    season.year = new_year
    season.half = new_half
    if name is not None:
        season.name = name
    season.start_date = new_start
    season.end_date = new_end
    await session.flush()
    await log_action(
        session,
        actor_id,
        "season.update",
        "season",
        season.id,
        {"year": new_year, "half": new_half.value, "name": season.name},
    )
    return season


async def _season_references(session: AsyncSession, season_id: int) -> list[str]:
    """Что ссылается на сезон. Пустой сезон можно удалить, непустой — нет (ТЗ, 2.1)."""
    checks = (
        ("турниры", select(Tournament.id).where(Tournament.season_id == season_id)),
        ("трансферные окна", select(TransferWindow.id).where(TransferWindow.season_id == season_id)),
        ("составы", select(SquadMembership.id).where(SquadMembership.season_id == season_id)),
        ("заявки", select(SquadApplication.id).where(SquadApplication.season_id == season_id)),
        ("награды", select(PlayerAward.id).where(PlayerAward.season_id == season_id)),
    )
    found = []
    for label, query in checks:
        if await session.scalar(query.limit(1)) is not None:
            found.append(label)
    return found


async def delete_season(
    session: AsyncSession, season_id: int, *, actor_id: int | None = None
) -> None:
    """Удаление пустого сезона: без турниров, окон, составов, заявок и наград (ТЗ, 2.1)."""
    season = await get_season(session, season_id)
    references = await _season_references(session, season.id)
    if references:
        raise ConflictError("SEASON_NOT_EMPTY", "Сезон не пустой: есть " + ", ".join(references))
    name = season.name
    await session.delete(season)
    await session.flush()
    await log_action(session, actor_id, "season.delete", "season", season_id, {"name": name})


# --- CRUD трансферных окон (ТЗ, 2.1) ----------------------------------------------------------


async def get_transfer_window(session: AsyncSession, window_id: int) -> TransferWindow:
    window = await session.get(TransferWindow, window_id)
    if window is None:
        raise NotFoundError("Трансферное окно не найдено", code="WINDOW_NOT_FOUND")
    return window


async def list_transfer_windows(session: AsyncSession, season_id: int) -> list[TransferWindow]:
    """Трансферные окна сезона для панели админа (ТЗ, 3.1, 6.2). Порядок — по дате начала."""
    await get_season(session, season_id)
    return list(
        await session.scalars(
            select(TransferWindow)
            .where(TransferWindow.season_id == season_id)
            .order_by(TransferWindow.starts_on, TransferWindow.id)
        )
    )


def _ensure_window_dates(starts_on: date, ends_on: date) -> None:
    if ends_on < starts_on:
        raise AppError("VALIDATION_ERROR", "Дата окончания окна не может быть раньше даты начала")


async def _ensure_window_fits(
    session: AsyncSession,
    season: Season,
    *,
    starts_on: date,
    ends_on: date,
    exclude_id: int | None = None,
) -> None:
    """Окно внутри дат сезона; окна одного сезона не пересекаются (ТЗ, 2.1)."""
    if starts_on < season.start_date or ends_on > season.end_date:
        raise AppError("WINDOW_OUTSIDE_SEASON", "Трансферное окно должно быть внутри дат сезона")
    query = select(TransferWindow.id).where(
        TransferWindow.season_id == season.id,
        TransferWindow.starts_on <= ends_on,
        TransferWindow.ends_on >= starts_on,
    )
    if exclude_id is not None:
        query = query.where(TransferWindow.id != exclude_id)
    if await session.scalar(query.limit(1)) is not None:
        raise ConflictError("WINDOWS_OVERLAP", "Трансферные окна сезона не должны пересекаться")


async def create_transfer_window(
    session: AsyncSession,
    season_id: int,
    *,
    starts_on: date,
    ends_on: date,
    actor_id: int | None = None,
) -> TransferWindow:
    season = await get_season(session, season_id)
    _ensure_window_dates(starts_on, ends_on)
    await _ensure_window_fits(session, season, starts_on=starts_on, ends_on=ends_on)
    window = TransferWindow(season_id=season.id, starts_on=starts_on, ends_on=ends_on)
    session.add(window)
    await session.flush()
    await log_action(
        session,
        actor_id,
        "transfer_window.create",
        "transfer_window",
        window.id,
        {"season_id": season.id, "starts_on": starts_on.isoformat(), "ends_on": ends_on.isoformat()},
    )
    return window


async def update_transfer_window(
    session: AsyncSession,
    window_id: int,
    *,
    starts_on: date | None = None,
    ends_on: date | None = None,
    actor_id: int | None = None,
) -> TransferWindow:
    window = await get_transfer_window(session, window_id)
    season = await get_season(session, window.season_id)
    new_start = window.starts_on if starts_on is None else starts_on
    new_end = window.ends_on if ends_on is None else ends_on
    _ensure_window_dates(new_start, new_end)
    await _ensure_window_fits(
        session, season, starts_on=new_start, ends_on=new_end, exclude_id=window.id
    )
    window.starts_on = new_start
    window.ends_on = new_end
    await session.flush()
    await log_action(
        session,
        actor_id,
        "transfer_window.update",
        "transfer_window",
        window.id,
        {"starts_on": new_start.isoformat(), "ends_on": new_end.isoformat()},
    )
    return window


async def delete_transfer_window(
    session: AsyncSession, window_id: int, *, actor_id: int | None = None
) -> None:
    window = await get_transfer_window(session, window_id)
    season_id = window.season_id
    await session.delete(window)
    await session.flush()
    await log_action(
        session,
        actor_id,
        "transfer_window.delete",
        "transfer_window",
        window_id,
        {"season_id": season_id},
    )
