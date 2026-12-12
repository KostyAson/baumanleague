"""Лимит легионеров при проведении заявок и отметке админом (ТЗ, 6.8)."""

from datetime import date

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import Season, Team
from app.models.enums import ApplicationStatus, ApplicationType
from app.services import application_decisions as decisions
from app.services import applications as apps
from app.services.legionnaires import get_legionnaire_slot, set_legionnaire
from tests.factories import make_membership, make_player, make_season, make_team

DAY = date(2026, 8, 25)  # до начала сезона (1 сентября) трансферное окно не нужно


@pytest.fixture
async def season(session: AsyncSession) -> Season:
    return await make_season(
        session, year=2026, start_date=date(2026, 9, 1), end_date=date(2026, 12, 30), is_current=True
    )


async def member(session: AsyncSession, team: Team, season: Season, **kw):
    player = await make_player(session, **kw)
    await make_membership(session, player, team, season, joined_on=DAY)
    return player


async def test_slot_state(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    slot = await get_legionnaire_slot(session, team.id)
    assert slot.can_apply and not slot.has_legionnaire

    await member(session, team, season, is_legionnaire=True)
    slot = await get_legionnaire_slot(session, team.id)
    assert slot.has_legionnaire and not slot.can_apply


async def test_approve_rechecks_roster_after_admin_marked_other_player(
    session: AsyncSession, season: Season
) -> None:
    """Между подачей и проведением админ отметил легионером другого игрока команды."""
    team = await make_team(session)
    teammate = await member(session, team, season)
    application = await apps.submit_application(
        session,
        team_id=team.id,
        application_type=ApplicationType.NEW_PLAYER,
        created_by=None,
        last_name="Легионер",
        first_name="Новый",
        is_legionnaire=True,
        today=DAY,
    )
    # заявка на легионера блокирует другие не должна, но set_legionnaire проверяет только состав
    await set_legionnaire(session, teammate.id, True, actor_id=None)

    with pytest.raises(AppError) as exc:
        await decisions.approve_application(session, application.id, actor_id=None, today=DAY)
    assert exc.value.code == "LEGIONNAIRE_LIMIT"
    await session.refresh(application)
    assert application.status == ApplicationStatus.PENDING  # заявку можно отклонить


async def test_approve_transfer_of_legionnaire_rechecks_roster(
    session: AsyncSession, season: Season
) -> None:
    team, source = await make_team(session), await make_team(session)
    legionnaire = await member(session, source, season, is_legionnaire=True)
    application = await apps.submit_application(
        session,
        team_id=team.id,
        application_type=ApplicationType.TRANSFER,
        created_by=None,
        player_id=legionnaire.id,
        today=DAY,
    )
    # пока заявка ждёт согласия, в команду прямой операцией пришёл другой легионер
    from app.services import squads

    other = await make_player(session, is_legionnaire=True)
    await squads.add_player_to_team(session, other.id, team.id, actor_id=None, today=DAY)

    with pytest.raises(AppError) as exc:
        await decisions.consent_transfer(
            session, application.id, team_id=source.id, actor_id=None, today=DAY
        )
    assert exc.value.code == "LEGIONNAIRE_LIMIT"
    await session.refresh(application)
    assert application.status == ApplicationStatus.AWAITING_CONSENT


async def test_approved_legionnaire_application_does_not_block_itself(
    session: AsyncSession, season: Season
) -> None:
    team = await make_team(session)
    application = await apps.submit_application(
        session,
        team_id=team.id,
        application_type=ApplicationType.NEW_PLAYER,
        created_by=None,
        last_name="Один",
        first_name="Легионер",
        is_legionnaire=True,
        today=DAY,
    )
    await decisions.approve_application(session, application.id, actor_id=None, today=DAY)
    slot = await get_legionnaire_slot(session, team.id)
    assert slot.has_legionnaire and not slot.has_pending_application


async def test_admin_marking_second_legionnaire_is_blocked(
    session: AsyncSession, season: Season
) -> None:
    team = await make_team(session)
    await member(session, team, season, is_legionnaire=True)
    regular = await member(session, team, season)
    with pytest.raises(AppError) as exc:
        await set_legionnaire(session, regular.id, True, actor_id=None)
    assert exc.value.code == "LEGIONNAIRE_LIMIT"
    assert not regular.is_legionnaire


async def test_admin_can_mark_and_unmark(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    player = await member(session, team, season)
    assert (await set_legionnaire(session, player.id, True, actor_id=None)).is_legionnaire
    # повторная отметка того же игрока не упирается в лимит самого себя
    assert (await set_legionnaire(session, player.id, True, actor_id=None)).is_legionnaire
    assert not (await set_legionnaire(session, player.id, False, actor_id=None)).is_legionnaire
    # свободный агент отмечается без проверки состава
    free = await make_player(session)
    assert (await set_legionnaire(session, free.id, True, actor_id=None)).is_legionnaire
