"""Ограничения БД на протокол, капитанов и аккаунты (раздел 9 ТЗ)."""

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import MatchEvent, MatchLineup, User
from app.models.enums import EventType, UserRole
from tests.factories import (
    make_match,
    make_player,
    make_season,
    make_team,
    make_tournament,
    make_user,
)
from tests.helpers import expect_integrity_error


async def test_one_goalkeeper_per_team_in_match(session: AsyncSession) -> None:
    season = await make_season(session)
    team_a, team_b = await make_team(session), await make_team(session)
    tournament = await make_tournament(session, season)
    match = await make_match(session, tournament, team_a, team_b)
    gk1, gk2 = await make_player(session), await make_player(session)
    session.add(
        MatchLineup(match_id=match.id, player_id=gk1.id, team_id=team_a.id, is_goalkeeper=True)
    )
    await session.flush()
    await expect_integrity_error(
        session, MatchLineup(match_id=match.id, player_id=gk2.id, team_id=team_a.id, is_goalkeeper=True)
    )


async def test_captain_unique_across_teams(session: AsyncSession) -> None:
    team_a, team_b = await make_team(session), await make_team(session)
    player = await make_player(session)
    team_a.captain_player_id = player.id
    await session.flush()
    savepoint = await session.begin_nested()
    team_b.captain_player_id = player.id
    with pytest.raises(IntegrityError):
        await session.flush()
    await savepoint.rollback()


async def test_user_team_rules(session: AsyncSession) -> None:
    team = await make_team(session)
    await make_user(session, role=UserRole.CAPTAIN, team=team)
    # второй аккаунт на ту же команду
    await expect_integrity_error(
        session, User(login="second", password_hash="x", role=UserRole.CAPTAIN, team_id=team.id)
    )
    # капитан без команды
    await expect_integrity_error(
        session, User(login="orphan", password_hash="x", role=UserRole.CAPTAIN)
    )
    # админ с командой
    other = await make_team(session)
    await expect_integrity_error(
        session, User(login="adm", password_hash="x", role=UserRole.ADMIN, team_id=other.id)
    )


async def test_user_login_unique(session: AsyncSession) -> None:
    await make_user(session, login="same")
    await expect_integrity_error(
        session, User(login="same", password_hash="x", role=UserRole.ADMIN)
    )


async def test_event_constraints(session: AsyncSession) -> None:
    season = await make_season(session)
    team_a, team_b = await make_team(session), await make_team(session)
    tournament = await make_tournament(session, season)
    match = await make_match(session, tournament, team_a, team_b)
    p1, p2 = await make_player(session), await make_player(session)

    def event(**kw) -> MatchEvent:
        data = {"match_id": match.id, "team_id": team_a.id, "player_id": p1.id}
        return MatchEvent(**(data | kw))

    session.add(event(type=EventType.GOAL, assist_player_id=p2.id, minute=60))
    await session.flush()
    # Верхняя граница минуты снята для архива (минуты 500+), нижняя — от 1
    await expect_integrity_error(session, event(type=EventType.GOAL, minute=0))
    await expect_integrity_error(session, event(type=EventType.YELLOW, assist_player_id=p2.id))
    await expect_integrity_error(session, event(type=EventType.GOAL, assist_player_id=p1.id))


async def test_lineup_shirt_number_range(session: AsyncSession) -> None:
    """Номер на футболке в составе матча: 0..999, как у squad_membership (задача 4.6)."""
    season = await make_season(session)
    team_a, team_b = await make_team(session), await make_team(session)
    tournament = await make_tournament(session, season)
    match = await make_match(session, tournament, team_a, team_b)
    player, extra, negative = (
        await make_player(session),
        await make_player(session),
        await make_player(session),
    )

    # Границы диапазона допустимы
    session.add(
        MatchLineup(match_id=match.id, player_id=player.id, team_id=team_a.id, shirt_number=999)
    )
    session.add(
        MatchLineup(match_id=match.id, player_id=extra.id, team_id=team_a.id, shirt_number=0)
    )
    await session.flush()

    await expect_integrity_error(
        session,
        MatchLineup(
            match_id=match.id, player_id=negative.id, team_id=team_a.id, shirt_number=1000
        ),
    )
    await expect_integrity_error(
        session,
        MatchLineup(match_id=match.id, player_id=negative.id, team_id=team_a.id, shirt_number=-1),
    )
