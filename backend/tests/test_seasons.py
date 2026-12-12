"""«Открыть сезон»: перенос составов (ТЗ, 3.1, 6.7)."""

from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFoundError
from app.models import Season, SquadMembership
from app.models.enums import JoinedVia, LeftVia, SeasonHalf
from app.services import seasons as seasons_service
from app.services import squads
from app.services.seasons import get_current_season, get_previous_season, open_season
from tests.factories import make_membership, make_player, make_season, make_team, make_window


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
