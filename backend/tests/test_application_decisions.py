"""Решения по заявкам, согласие на переход, проведение (ТЗ, 6.3, 6.5, 6.8)."""

from datetime import date

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, PermissionDeniedError
from app.models import Player, Season, SquadMembership, Team, User
from app.models.enums import (
    ApplicationStatus,
    ApplicationType,
    JoinedVia,
    LeftVia,
    UserRole,
)
from app.services import application_decisions as decisions
from app.services import applications as apps
from app.services import squads
from tests.factories import make_membership, make_player, make_season, make_team, make_window

SEASON_START = date(2026, 9, 1)
IN_WINDOW = date(2026, 9, 10)
AFTER_WINDOW = date(2026, 10, 20)


@pytest.fixture
async def season(session: AsyncSession) -> Season:
    season = await make_season(
        session, year=2026, start_date=SEASON_START, end_date=date(2026, 12, 30), is_current=True
    )
    await make_window(session, season, date(2026, 9, 5), date(2026, 9, 15))
    return season


async def member(session: AsyncSession, team: Team, season: Season, **kw) -> Player:
    player = await make_player(session, **kw)
    await make_membership(session, player, team, season, joined_on=SEASON_START)
    return player


async def submit(session: AsyncSession, team: Team, kind: ApplicationType, **kw):
    return await apps.submit_application(
        session, team_id=team.id, application_type=kind, created_by=None, today=IN_WINDOW, **kw
    )


async def account(session: AsyncSession, name: str = "acc") -> User:
    user = User(login=f"{name}-{id(name)}", password_hash="x", role=UserRole.ADMIN)
    session.add(user)
    await session.flush()
    return user


# --- new_player / return: решает админ ---


async def test_approve_new_player_creates_player_and_membership(
    session: AsyncSession, season: Season
) -> None:
    team = await make_team(session)
    admin = await account(session)
    application = await submit(
        session,
        team,
        ApplicationType.NEW_PLAYER,
        last_name="Новиков",
        first_name="Николай",
        birth_date=date(2005, 1, 1),
        is_legionnaire=True,
    )

    result = await decisions.approve_application(
        session, application.id, actor_id=admin.id, today=AFTER_WINDOW
    )

    assert result.status == ApplicationStatus.APPROVED
    assert (result.reviewed_by, result.reviewed_at is not None) == (admin.id, True)
    player = await session.get(Player, result.player_id)
    assert player is not None and player.last_name == "Новиков" and player.is_legionnaire
    membership = await squads.get_active_membership(session, player.id)
    assert membership is not None
    assert (membership.team_id, membership.joined_via) == (team.id, JoinedVia.NEW_PLAYER)
    assert (membership.application_id, membership.joined_on) == (application.id, AFTER_WINDOW)
    assert membership.season_id == season.id


async def test_approve_return(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    player = await make_player(session)
    application = await submit(session, team, ApplicationType.RETURN, player_id=player.id)
    await decisions.approve_application(session, application.id, actor_id=None, today=IN_WINDOW)
    membership = await squads.get_active_membership(session, player.id)
    assert membership is not None and membership.joined_via == JoinedVia.RETURN


async def test_approve_return_fails_if_player_joined_elsewhere_meanwhile(
    session: AsyncSession, season: Season
) -> None:
    team, other = await make_team(session), await make_team(session)
    player = await make_player(session)
    application = await submit(session, team, ApplicationType.RETURN, player_id=player.id)
    await squads.add_player_to_team(session, player.id, other.id, actor_id=None, today=IN_WINDOW)
    with pytest.raises(AppError) as exc:
        await decisions.approve_application(session, application.id, actor_id=None)
    assert exc.value.code == "PLAYER_NOT_FREE_AGENT"


async def test_reject_stores_reason_and_frees_player(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    player = await make_player(session)
    application = await submit(session, team, ApplicationType.RETURN, player_id=player.id)
    rejected = await decisions.reject_application(
        session, application.id, actor_id=None, reason="нет документов"
    )
    assert rejected.status == ApplicationStatus.REJECTED
    assert rejected.reject_reason == "нет документов"
    # после отклонения по игроку можно подать заявку снова
    await submit(session, team, ApplicationType.RETURN, player_id=player.id)


async def test_decided_application_cannot_be_decided_again(
    session: AsyncSession, season: Season
) -> None:
    team = await make_team(session)
    player = await make_player(session)
    application = await submit(session, team, ApplicationType.RETURN, player_id=player.id)
    await decisions.approve_application(session, application.id, actor_id=None, today=IN_WINDOW)
    for call in (decisions.approve_application, decisions.reject_application):
        with pytest.raises(AppError) as exc:
            await call(session, application.id, actor_id=None)
        assert exc.value.code == "APPLICATION_ALREADY_DECIDED"
    with pytest.raises(AppError) as exc:
        await apps.cancel_application(session, application.id, actor_id=None)
    assert exc.value.code == "APPLICATION_ALREADY_DECIDED"


# --- transfer: согласие прежней команды ---


async def transfer_request(session: AsyncSession, season: Season):
    new_team, source = await make_team(session), await make_team(session)
    player = await member(session, source, season)
    application = await submit(session, new_team, ApplicationType.TRANSFER, player_id=player.id)
    return new_team, source, player, application


async def test_consent_executes_transfer_immediately(session: AsyncSession, season: Season) -> None:
    new_team, source, player, application = await transfer_request(session, season)
    captain = await account(session, "captain")

    result = await decisions.consent_transfer(
        session, application.id, team_id=source.id, actor_id=captain.id, today=AFTER_WINDOW
    )

    assert result.status == ApplicationStatus.APPROVED
    assert (result.consent_by, result.reviewed_by) == (captain.id, captain.id)
    assert result.consent_at is not None and result.reviewed_at is not None
    new = await squads.get_active_membership(session, player.id)
    assert new is not None
    assert (new.team_id, new.joined_via, new.application_id) == (
        new_team.id,
        JoinedVia.TRANSFER,
        application.id,
    )
    old = await session.get(SquadMembership, new.previous_membership_id)
    assert old is not None
    assert (old.team_id, old.left_via, old.left_on) == (source.id, LeftVia.TRANSFER, AFTER_WINDOW)


async def test_consent_only_by_source_team(session: AsyncSession, season: Season) -> None:
    new_team, source, _, application = await transfer_request(session, season)
    for wrong_team in (new_team, await make_team(session)):
        with pytest.raises(PermissionDeniedError) as exc:
            await decisions.consent_transfer(
                session, application.id, team_id=wrong_team.id, actor_id=None
            )
        assert exc.value.code == "NOT_SOURCE_TEAM"
        with pytest.raises(PermissionDeniedError):
            await decisions.decline_transfer(
                session, application.id, team_id=wrong_team.id, actor_id=None
            )


async def test_consent_only_for_transfers(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    player = await make_player(session)
    application = await submit(session, team, ApplicationType.RETURN, player_id=player.id)
    with pytest.raises(AppError) as exc:
        await decisions.consent_transfer(session, application.id, team_id=team.id, actor_id=None)
    assert exc.value.code == "NOT_A_TRANSFER"


async def test_consent_works_after_window_closed(session: AsyncSession, season: Season) -> None:
    """Заявка подана в окно, согласие — после его закрытия (ТЗ, 6.3)."""
    _, source, player, application = await transfer_request(session, season)
    result = await decisions.consent_transfer(
        session, application.id, team_id=source.id, actor_id=None, today=AFTER_WINDOW
    )
    assert result.status == ApplicationStatus.APPROVED


async def test_decline_then_admin_approves_or_rejects(
    session: AsyncSession, season: Season
) -> None:
    new_team, source, player, application = await transfer_request(session, season)
    declined = await decisions.decline_transfer(
        session, application.id, team_id=source.id, actor_id=None, comment="нужен нам"
    )
    assert declined.status == ApplicationStatus.CONSENT_DECLINED
    assert declined.consent_comment == "нужен нам" and declined.consent_at is not None
    # прежняя команда после отказа больше ничего решать не может
    for call in (decisions.consent_transfer, decisions.decline_transfer):
        with pytest.raises(AppError) as exc:
            await call(session, application.id, team_id=source.id, actor_id=None)
        assert exc.value.code == "APPLICATION_ALREADY_DECIDED"
    # админ подтверждает переход вопреки отказу
    result = await decisions.approve_application(
        session, application.id, actor_id=None, today=AFTER_WINDOW
    )
    assert result.status == ApplicationStatus.APPROVED
    membership = await squads.get_active_membership(session, player.id)
    assert membership is not None and membership.team_id == new_team.id


async def test_admin_can_reject_declined_transfer(session: AsyncSession, season: Season) -> None:
    _, source, player, application = await transfer_request(session, season)
    await decisions.decline_transfer(session, application.id, team_id=source.id, actor_id=None)
    rejected = await decisions.reject_application(
        session, application.id, actor_id=None, reason="отказ обоснован"
    )
    assert rejected.status == ApplicationStatus.REJECTED
    membership = await squads.get_active_membership(session, player.id)
    assert membership is not None and membership.team_id == source.id


async def test_admin_can_decide_transfer_without_waiting(
    session: AsyncSession, season: Season
) -> None:
    new_team, _, player, application = await transfer_request(session, season)
    assert application.status == ApplicationStatus.AWAITING_CONSENT
    await decisions.approve_application(session, application.id, actor_id=None, today=IN_WINDOW)
    membership = await squads.get_active_membership(session, player.id)
    assert membership is not None and membership.team_id == new_team.id


async def test_transfer_fails_if_player_left_source_team(
    session: AsyncSession, season: Season
) -> None:
    other = await make_team(session)
    _, source, player, application = await transfer_request(session, season)
    # игрока перевёл админ мимо заявки
    await squads.transfer_player(session, player.id, other.id, actor_id=None, today=IN_WINDOW)
    with pytest.raises(AppError) as exc:
        await decisions.consent_transfer(
            session, application.id, team_id=source.id, actor_id=None
        )
    assert exc.value.code == "PLAYER_NOT_IN_SOURCE_TEAM"


async def test_release_converts_waiting_transfer_to_return(
    session: AsyncSession, season: Season
) -> None:
    """Исключение из прежней команды превращает ожидающий transfer в return/pending (ТЗ, 6.3)."""
    new_team, source, player, application = await transfer_request(session, season)
    declined_team = await make_team(session)

    await squads.release_player(session, player.id, actor_id=None, today=IN_WINDOW)

    await session.refresh(application)
    assert application.type == ApplicationType.RETURN
    assert application.status == ApplicationStatus.PENDING
    assert application.from_team_id is None and application.team_id == new_team.id
    # дальше заявку решает админ как обычное возвращение
    await decisions.approve_application(session, application.id, actor_id=None, today=IN_WINDOW)
    membership = await squads.get_active_membership(session, player.id)
    assert membership is not None
    assert (membership.team_id, membership.joined_via) == (new_team.id, JoinedVia.RETURN)
    assert declined_team.id != new_team.id


async def test_release_converts_declined_transfer_too(
    session: AsyncSession, season: Season
) -> None:
    _, source, player, application = await transfer_request(session, season)
    await decisions.decline_transfer(session, application.id, team_id=source.id, actor_id=None)
    await squads.release_player(session, player.id, actor_id=None, today=IN_WINDOW)
    await session.refresh(application)
    assert (application.type, application.status) == (
        ApplicationType.RETURN,
        ApplicationStatus.PENDING,
    )
