"""«Открыть сезон»: перенос составов (ТЗ, 3.1, 6.7)."""

from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFoundError
from app.models import AuditLog, Season, SquadMembership, TransferWindow, User
from app.models.enums import JoinedVia, LeftVia, SeasonHalf, UserRole
from app.services import seasons as seasons_service
from app.services import squads
from app.services.seasons import get_current_season, get_previous_season, open_season
from tests.factories import (
    make_membership,
    make_player,
    make_season,
    make_team,
    make_tournament,
    make_window,
)


@pytest.fixture
async def autumn(session: AsyncSession) -> Season:
    return await make_season(
        session,
        year=2025,
        half=SeasonHalf.AUTUMN,
        start_date=date(2025, 9, 1),
        end_date=date(2025, 12, 31),
        is_current=True,
    )


@pytest.fixture
async def spring(session: AsyncSession, autumn: Season) -> Season:
    return await make_season(
        session, year=2026, start_date=date(2026, 2, 1), end_date=date(2026, 6, 30)
    )


async def test_previous_season_is_the_one_started_right_before(
    session: AsyncSession, autumn: Season, spring: Season
) -> None:
    older = await make_season(
        session, year=2024, start_date=date(2024, 2, 1), end_date=date(2024, 6, 30)
    )
    assert (await get_previous_season(session, spring)).id == autumn.id  # type: ignore[union-attr]
    assert (await get_previous_season(session, autumn)).id == older.id  # type: ignore[union-attr]
    assert await get_previous_season(session, older) is None


async def test_open_season_switches_current(
    session: AsyncSession, autumn: Season, spring: Season
) -> None:
    opened, carried = await open_season(session, spring.id, actor_id=None)
    assert carried == 0 and opened.is_current
    await session.refresh(autumn)
    assert not autumn.is_current
    assert (await get_current_season(session)).id == spring.id


async def test_open_season_handles_membership_joined_after_season_end(
    session: AsyncSession, autumn: Season, spring: Season
) -> None:
    """Членство, начавшееся позже конца прошлого сезона, не даёт даты ухода раньше прихода."""
    team = await make_team(session)
    player = await make_player(session)
    # приход позже конца сезона (например, заявка проведена задним числом)
    membership = await make_membership(
        session, player, team, autumn, joined_on=date(2026, 1, 15)
    )

    opened, carried = await open_season(session, spring.id, actor_id=None)

    assert carried == 1
    await session.refresh(membership)
    assert (membership.left_on, membership.left_via) == (date(2026, 1, 15), LeftVia.SEASON_END)
    new = await squads.get_active_membership(session, player.id)
    assert new is not None and new.season_id == spring.id


async def test_open_season_carries_over_active_squads(
    session: AsyncSession, autumn: Season, spring: Season
) -> None:
    team, other = await make_team(session), await make_team(session)
    p1, p2, free, left = [await make_player(session) for _ in range(4)]
    old1 = await make_membership(session, p1, team, autumn, joined_on=date(2025, 9, 1))
    await make_membership(session, p2, other, autumn, joined_on=date(2025, 9, 1))
    # тот, кого уже исключили, и свободный агент не переносятся
    await make_membership(
        session, left, team, autumn, joined_on=date(2025, 9, 1), left_on=date(2025, 10, 1),
        left_via=LeftVia.RELEASE,
    )  # fmt: skip

    opened, carried = await open_season(session, spring.id, actor_id=None)

    assert carried == 2
    await session.refresh(old1)
    assert (old1.left_on, old1.left_via) == (autumn.end_date, LeftVia.SEASON_END)
    new = await squads.get_active_membership(session, p1.id)
    assert new is not None
    assert (new.season_id, new.team_id, new.joined_via) == (spring.id, team.id, JoinedVia.CARRIED_OVER)
    assert (new.joined_on, new.previous_membership_id) == (spring.start_date, old1.id)
    assert await squads.get_active_membership(session, free.id) is None
    assert await squads.get_active_membership(session, left.id) is None
    rows = list(await session.scalars(select(SquadMembership).where(SquadMembership.season_id == spring.id)))
    assert {r.player_id for r in rows} == {p1.id, p2.id}


async def test_carried_over_legionnaire_is_not_rechecked(
    session: AsyncSession, autumn: Season, spring: Season
) -> None:
    team = await make_team(session)
    # в прошлом сезоне было две отметки легионера (например, импорт архива): перенос должен пройти
    for _ in range(2):
        player = await make_player(session, is_legionnaire=True)
        await make_membership(session, player, team, autumn, joined_on=date(2025, 9, 1))
    _, carried = await open_season(session, spring.id, actor_id=None)
    assert carried == 2


async def test_captain_and_account_do_not_change(
    session: AsyncSession, autumn: Season, spring: Season
) -> None:
    from app.services import teams as teams_service

    created = await teams_service.create_team(session, name="A", short_name="A")
    player = await make_player(session)
    await make_membership(session, player, created.team, autumn, joined_on=date(2025, 9, 1))
    await teams_service.set_captain(session, created.team.id, player.id)

    await open_season(session, spring.id, actor_id=None)
    await session.refresh(created.team)
    assert created.team.captain_player_id == player.id
    assert created.account.team_id == created.team.id and created.account.is_active


async def test_open_season_errors(session: AsyncSession, autumn: Season, spring: Season) -> None:
    with pytest.raises(NotFoundError):
        await open_season(session, -1, actor_id=None)
    with pytest.raises(AppError) as exc:
        await open_season(session, autumn.id, actor_id=None)
    assert exc.value.code == "SEASON_ALREADY_CURRENT"
    overlapping = await make_season(
        session, year=2027, start_date=date(2026, 6, 1), end_date=date(2026, 12, 1)
    )
    with pytest.raises(AppError) as exc:
        await open_season(session, overlapping.id, actor_id=None)
    assert exc.value.code == "SEASONS_OVERLAP"


async def test_get_current_season_requires_one(session: AsyncSession) -> None:
    with pytest.raises(AppError) as exc:
        await get_current_season(session)
    assert exc.value.code == "NO_CURRENT_SEASON"


async def test_transfer_window_rules(session: AsyncSession, spring: Season) -> None:
    await make_window(session, spring, date(2026, 2, 10), date(2026, 2, 20))
    await make_window(session, spring, date(2026, 4, 1), date(2026, 4, 5))
    check = seasons_service.ensure_transfer_window_open
    await check(session, spring, date(2026, 1, 15))  # до старта сезона
    await check(session, spring, date(2026, 2, 20))  # граница окна включена
    await check(session, spring, date(2026, 4, 3))  # второе окно
    for closed in (date(2026, 2, 1), date(2026, 3, 1), date(2026, 4, 6)):
        with pytest.raises(AppError) as exc:
            await check(session, spring, closed)
        assert exc.value.code == "TRANSFER_WINDOW_CLOSED"


# --- CRUD сезонов и трансферных окон (ТЗ, 2.1) ------------------------------------------------


async def test_create_season_builds_default_names(session: AsyncSession) -> None:
    spring = await seasons_service.create_season(
        session,
        year=2030,
        half=SeasonHalf.SPRING,
        start_date=date(2030, 2, 1),
        end_date=date(2030, 6, 30),
    )
    autumn = await seasons_service.create_season(
        session,
        year=2030,
        half=SeasonHalf.AUTUMN,
        start_date=date(2030, 9, 1),
        end_date=date(2030, 12, 31),
    )
    assert spring.name == "Весна 2030"
    assert autumn.name == "Осень 2030"


async def test_create_season_with_explicit_name(session: AsyncSession) -> None:
    season = await seasons_service.create_season(
        session,
        year=2031,
        half=SeasonHalf.SPRING,
        start_date=date(2031, 2, 1),
        end_date=date(2031, 6, 30),
        name="Особый сезон",
    )
    assert season.name == "Особый сезон"


async def test_create_season_duplicate_and_bad_dates(session: AsyncSession) -> None:
    await seasons_service.create_season(
        session,
        year=2032,
        half=SeasonHalf.SPRING,
        start_date=date(2032, 2, 1),
        end_date=date(2032, 6, 30),
    )
    with pytest.raises(AppError) as exc:
        await seasons_service.create_season(
            session,
            year=2032,
            half=SeasonHalf.SPRING,
            start_date=date(2032, 2, 1),
            end_date=date(2032, 6, 30),
        )
    assert exc.value.code == "SEASON_EXISTS"
    with pytest.raises(AppError) as exc:
        await seasons_service.create_season(
            session,
            year=2033,
            half=SeasonHalf.SPRING,
            start_date=date(2033, 6, 1),
            end_date=date(2033, 2, 1),
        )
    assert exc.value.code == "VALIDATION_ERROR"


async def test_update_season(session: AsyncSession) -> None:
    season = await seasons_service.create_season(
        session,
        year=2034,
        half=SeasonHalf.SPRING,
        start_date=date(2034, 2, 1),
        end_date=date(2034, 6, 30),
    )
    updated = await seasons_service.update_season(
        session,
        season.id,
        name="Другое имя",
        start_date=date(2034, 3, 1),
        end_date=date(2034, 7, 31),
    )
    assert (updated.name, updated.start_date, updated.end_date) == (
        "Другое имя",
        date(2034, 3, 1),
        date(2034, 7, 31),
    )
    # смена года и половины пересобирает имя по умолчанию
    regenerated = await seasons_service.update_season(
        session, season.id, year=2035, half=SeasonHalf.AUTUMN
    )
    assert (regenerated.year, regenerated.half, regenerated.name) == (
        2035,
        SeasonHalf.AUTUMN,
        "Осень 2035",
    )


async def test_update_season_conflicts(session: AsyncSession) -> None:
    spring = await seasons_service.create_season(
        session,
        year=2036,
        half=SeasonHalf.SPRING,
        start_date=date(2036, 2, 1),
        end_date=date(2036, 6, 30),
    )
    await seasons_service.create_season(
        session,
        year=2036,
        half=SeasonHalf.AUTUMN,
        start_date=date(2036, 9, 1),
        end_date=date(2036, 12, 31),
    )
    with pytest.raises(AppError) as exc:
        await seasons_service.update_season(session, spring.id, half=SeasonHalf.AUTUMN)
    assert exc.value.code == "SEASON_EXISTS"
    with pytest.raises(NotFoundError):
        await seasons_service.update_season(session, -1, name="X")


async def test_delete_empty_season(session: AsyncSession) -> None:
    season = await seasons_service.create_season(
        session,
        year=2037,
        half=SeasonHalf.SPRING,
        start_date=date(2037, 2, 1),
        end_date=date(2037, 6, 30),
    )
    await seasons_service.delete_season(session, season.id)
    assert await session.get(Season, season.id) is None
    with pytest.raises(NotFoundError):
        await seasons_service.delete_season(session, -1)


async def test_delete_season_with_tournament(session: AsyncSession) -> None:
    season = await make_season(session, year=2038)
    await make_tournament(session, season)
    with pytest.raises(AppError) as exc:
        await seasons_service.delete_season(session, season.id)
    assert exc.value.code == "SEASON_NOT_EMPTY"


async def test_delete_season_with_window_only(session: AsyncSession) -> None:
    season = await make_season(session, year=2039)
    await make_window(session, season, season.start_date, season.start_date)
    with pytest.raises(AppError) as exc:
        await seasons_service.delete_season(session, season.id)
    assert exc.value.code == "SEASON_NOT_EMPTY"


async def test_transfer_window_crud(session: AsyncSession) -> None:
    season = await make_season(session, year=2040)
    window = await seasons_service.create_transfer_window(
        session, season.id, starts_on=date(2040, 2, 5), ends_on=date(2040, 2, 20)
    )
    assert (window.starts_on, window.ends_on) == (date(2040, 2, 5), date(2040, 2, 20))

    updated = await seasons_service.update_transfer_window(
        session, window.id, ends_on=date(2040, 2, 25)
    )
    assert updated.ends_on == date(2040, 2, 25)

    await seasons_service.delete_transfer_window(session, window.id)
    assert await session.get(TransferWindow, window.id) is None


async def test_transfer_window_must_be_inside_season(session: AsyncSession) -> None:
    season = await make_season(
        session, year=2041, start_date=date(2041, 2, 1), end_date=date(2041, 6, 30)
    )
    for starts_on, ends_on in (
        (date(2041, 1, 1), date(2041, 2, 10)),
        (date(2041, 6, 1), date(2041, 7, 1)),
    ):
        with pytest.raises(AppError) as exc:
            await seasons_service.create_transfer_window(
                session, season.id, starts_on=starts_on, ends_on=ends_on
            )
        assert exc.value.code == "WINDOW_OUTSIDE_SEASON"


async def test_transfer_window_dates_order(session: AsyncSession) -> None:
    season = await make_season(
        session, year=2042, start_date=date(2042, 2, 1), end_date=date(2042, 6, 30)
    )
    with pytest.raises(AppError) as exc:
        await seasons_service.create_transfer_window(
            session, season.id, starts_on=date(2042, 3, 10), ends_on=date(2042, 3, 1)
        )
    assert exc.value.code == "VALIDATION_ERROR"


async def test_transfer_windows_do_not_overlap(session: AsyncSession) -> None:
    season = await make_season(
        session, year=2043, start_date=date(2043, 2, 1), end_date=date(2043, 6, 30)
    )
    await seasons_service.create_transfer_window(
        session, season.id, starts_on=date(2043, 2, 1), ends_on=date(2043, 2, 28)
    )
    for starts_on in (date(2043, 2, 20), date(2043, 2, 28)):
        with pytest.raises(AppError) as exc:
            await seasons_service.create_transfer_window(
                session, season.id, starts_on=starts_on, ends_on=date(2043, 3, 10)
            )
        assert exc.value.code == "WINDOWS_OVERLAP"

    second = await seasons_service.create_transfer_window(
        session, season.id, starts_on=date(2043, 3, 1), ends_on=date(2043, 3, 10)
    )
    with pytest.raises(AppError) as exc:
        await seasons_service.update_transfer_window(
            session, second.id, starts_on=date(2043, 2, 15)
        )
    assert exc.value.code == "WINDOWS_OVERLAP"


async def test_transfer_window_not_found(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await seasons_service.update_transfer_window(session, -1, ends_on=date(2044, 1, 1))
    with pytest.raises(NotFoundError):
        await seasons_service.delete_transfer_window(session, -1)


async def test_season_and_window_actions_are_audited(session: AsyncSession) -> None:
    admin = User(login="adm-season", password_hash="x", role=UserRole.ADMIN)
    session.add(admin)
    await session.flush()

    season = await seasons_service.create_season(
        session,
        year=2045,
        half=SeasonHalf.SPRING,
        start_date=date(2045, 2, 1),
        end_date=date(2045, 6, 30),
        actor_id=admin.id,
    )
    await seasons_service.update_season(session, season.id, name="X", actor_id=admin.id)
    window = await seasons_service.create_transfer_window(
        session,
        season.id,
        starts_on=date(2045, 2, 2),
        ends_on=date(2045, 2, 10),
        actor_id=admin.id,
    )
    await seasons_service.update_transfer_window(
        session, window.id, ends_on=date(2045, 2, 11), actor_id=admin.id
    )
    await seasons_service.delete_transfer_window(session, window.id, actor_id=admin.id)
    await seasons_service.delete_season(session, season.id, actor_id=admin.id)

    actions = set(
        await session.scalars(select(AuditLog.action).where(AuditLog.user_id == admin.id))
    )
    assert {
        "season.create",
        "season.update",
        "season.delete",
        "transfer_window.create",
        "transfer_window.update",
        "transfer_window.delete",
    } <= actions
