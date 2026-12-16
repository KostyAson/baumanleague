"""Ограничения БД на составы и заявки (раздел 9 ТЗ)."""

from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SquadApplication
from app.models.enums import ApplicationStatus, ApplicationType, JoinedVia, LeftVia
from tests.factories import make_membership, make_player, make_season, make_team
from tests.helpers import expect_integrity_error


async def test_membership_periods_must_not_overlap(session: AsyncSession) -> None:
    season = await make_season(session)
    team_a, team_b = await make_team(session), await make_team(session)
    player = await make_player(session)
    await make_membership(session, player, team_a, season, joined_on=date(2030, 2, 1))
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await make_membership(session, player, team_b, season, joined_on=date(2030, 3, 1))


async def test_membership_transfer_same_day_is_allowed(session: AsyncSession) -> None:
    """Уход и приход в один день (переход) — не пересечение периодов."""
    season = await make_season(session)
    team_a, team_b = await make_team(session), await make_team(session)
    player = await make_player(session)
    await make_membership(
        session,
        player,
        team_a,
        season,
        joined_on=date(2031, 2, 1),
        left_on=date(2031, 3, 1),
        left_via=LeftVia.TRANSFER,
    )
    await make_membership(
        session, player, team_b, season, joined_on=date(2031, 3, 1), joined_via=JoinedVia.TRANSFER
    )


async def test_membership_left_fields_together(session: AsyncSession) -> None:
    season = await make_season(session)
    team = await make_team(session)
    player = await make_player(session)
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await make_membership(
                session, player, team, season, joined_on=date(2032, 2, 1), left_on=date(2032, 3, 1)
            )


async def test_one_unresolved_application_per_player(session: AsyncSession) -> None:
    season = await make_season(session)
    team_a, team_b = await make_team(session), await make_team(session)
    player = await make_player(session)

    def application(team_id: int, status: ApplicationStatus) -> SquadApplication:
        return SquadApplication(
            type=ApplicationType.RETURN,
            season_id=season.id,
            team_id=team_id,
            player_id=player.id,
            status=status,
        )

    session.add(application(team_a.id, ApplicationStatus.PENDING))
    await session.flush()
    # Решённая заявка на того же игрока допустима
    session.add(application(team_a.id, ApplicationStatus.REJECTED))
    await session.flush()
    await expect_integrity_error(
        session, application(team_b.id, ApplicationStatus.PENDING)
    )


async def test_one_pending_new_player_application_per_person(session: AsyncSession) -> None:
    """Частичный уникальный индекс по (ФИО, дата рождения) для нерассмотренных new_player."""
    season = await make_season(session)
    team_a, team_b = await make_team(session), await make_team(session)

    def application(team_id: int, last_name: str = "Новый", status: ApplicationStatus = ApplicationStatus.PENDING) -> SquadApplication:
        return SquadApplication(
            type=ApplicationType.NEW_PLAYER,
            season_id=season.id,
            team_id=team_id,
            new_last_name=last_name,
            new_first_name="Игрок",
            new_birth_date=date(2003, 3, 3),
            status=status,
        )

    session.add(application(team_a.id))
    await session.flush()
    # другая команда и другой регистр — тот же человек, тот же pending — конфликт
    await expect_integrity_error(session, application(team_b.id, last_name="НОВЫЙ"))
    # решённая заявка на того же человека допустима
    session.add(application(team_a.id, status=ApplicationStatus.REJECTED))
    await session.flush()
    # другая дата рождения — другой человек
    other = application(team_b.id)
    other.new_birth_date = date(2001, 1, 1)
    session.add(other)
    await session.flush()


async def test_application_type_field_checks(session: AsyncSession) -> None:
    season = await make_season(session)
    team = await make_team(session)
    # transfer без from_team_id
    await expect_integrity_error(
        session, SquadApplication(
            type=ApplicationType.TRANSFER,
            season_id=season.id,
            team_id=team.id,
            status=ApplicationStatus.AWAITING_CONSENT,
        )
    )
    # return без player_id
    await expect_integrity_error(
        session, SquadApplication(
            type=ApplicationType.RETURN,
            season_id=season.id,
            team_id=team.id,
            status=ApplicationStatus.PENDING,
        )
    )
