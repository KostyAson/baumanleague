"""Исключения, возвращения и прямые операции с составами (ТЗ, 6.4, 6.5, 6.8)."""

from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import MatchEvent, MatchLineup, Season, Team
from app.models.enums import EventType, JoinedVia, LeftVia, MatchStatus, ProtocolStatus
from app.services import squads
from tests.factories import (
    make_match,
    make_membership,
    make_player,
    make_season,
    make_team,
    make_tournament,
)

TODAY = date(2026, 10, 1)


@pytest.fixture
async def season(session: AsyncSession) -> Season:
    return await make_season(
        session, year=2026, start_date=date(2026, 9, 1), end_date=date(2026, 12, 30), is_current=True
    )


async def roster_player(session, team: Team, season: Season, **kw):
    player = await make_player(session, **kw)
    membership = await make_membership(
        session, player, team, season, joined_on=date(2026, 9, 1)
    )
    return player, membership


async def test_release_makes_free_agent(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    player, _ = await roster_player(session, team, season)

    membership = await squads.release_player(session, player.id, actor_id=None, today=TODAY)

    assert membership.left_on == TODAY and membership.left_via == LeftVia.RELEASE
    assert await squads.get_active_membership(session, player.id) is None


async def test_release_by_team_checks_ownership(session: AsyncSession, season: Season) -> None:
    team, other = await make_team(session), await make_team(session)
    player, _ = await roster_player(session, team, season)
    with pytest.raises(AppError) as exc:
        await squads.release_player(session, player.id, actor_id=None, team_id=other.id)
    assert exc.value.code == "PLAYER_NOT_IN_TEAM"
    # свободного агента исключить нельзя
    await squads.release_player(session, player.id, actor_id=None, team_id=team.id, today=TODAY)
    with pytest.raises(AppError):
        await squads.release_player(session, player.id, actor_id=None, today=TODAY)


async def test_release_keeps_captain_mark(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    player, _ = await roster_player(session, team, season)
    team.captain_player_id = player.id
    await session.flush()

    await squads.release_player(session, player.id, actor_id=None, today=TODAY)
    await session.refresh(team)
    assert team.captain_player_id == player.id


async def test_release_clears_only_open_future_lineups(
    session: AsyncSession, season: Season
) -> None:
    team, rival = await make_team(session), await make_team(session)
    player, _ = await roster_player(session, team, season)
    tournament = await make_tournament(session, season)
    future = await make_match(session, tournament, team, rival)
    closed = await make_match(session, tournament, team, rival, home_score=1, away_score=0, round=2)
    for match in (future, closed):
        session.add(MatchLineup(match_id=match.id, player_id=player.id, team_id=team.id))
    await session.flush()

    await squads.release_player(session, player.id, actor_id=None, today=TODAY)

    rows = list(await session.scalars(select(MatchLineup.match_id)))
    assert rows == [closed.id]  # состав закрытого протокола не меняется
    assert closed.protocol_status == ProtocolStatus.CLOSED and future.status == MatchStatus.SCHEDULED


async def test_release_clears_player_events_in_open_matches(
    session: AsyncSession, season: Season
) -> None:
    """Исключение убирает из открытых матчей и события игрока, и его ассистентство."""
    team, rival = await make_team(session), await make_team(session)
    player, _ = await roster_player(session, team, season)
    partner, _ = await roster_player(session, team, season)
    tournament = await make_tournament(session, season)
    future = await make_match(session, tournament, team, rival)
    closed = await make_match(session, tournament, team, rival, home_score=1, away_score=0, round=2)
    for match in (future, closed):
        session.add(MatchLineup(match_id=match.id, player_id=player.id, team_id=team.id))
        session.add(MatchLineup(match_id=match.id, player_id=partner.id, team_id=team.id))
        session.add(
            MatchEvent(
                match_id=match.id, team_id=team.id, type=EventType.GOAL, player_id=partner.id,
                assist_player_id=player.id,
            )
        )
        session.add(
            MatchEvent(
                match_id=match.id, team_id=team.id, type=EventType.GOAL, player_id=player.id
            )
        )
    await session.flush()

    await squads.release_player(session, player.id, actor_id=None, today=TODAY)

    events = list(await session.scalars(select(MatchEvent)))
    # у закрытого матча события остались как есть, у открытого — ни событий игрока,
    # ни его ассистентства
    assert {event.match_id for event in events} == {closed.id}
    assert len(events) == 2
    assert any(event.player_id == player.id for event in events)  # закрытый матч не тронут
    assert any(event.assist_player_id == player.id for event in events)


async def test_transfer_clears_events_in_old_team_open_matches(
    session: AsyncSession, season: Season
) -> None:
    team, other, rival = [await make_team(session) for _ in range(3)]
    player, _ = await roster_player(session, team, season)
    match = await make_match(session, await make_tournament(session, season), team, rival)
    session.add(MatchLineup(match_id=match.id, player_id=player.id, team_id=team.id))
    session.add(
        MatchEvent(match_id=match.id, team_id=team.id, type=EventType.GOAL, player_id=player.id)
    )
    await session.flush()

    await squads.transfer_player(session, player.id, other.id, actor_id=None, today=TODAY)
    assert list(await session.scalars(select(MatchEvent))) == []


async def test_undo_release_restores_membership(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    player, membership = await roster_player(session, team, season)
    await squads.release_player(session, player.id, actor_id=None, today=TODAY)

    restored = await squads.undo_release(session, player.id, actor_id=None)

    assert restored.id == membership.id
    assert restored.left_on is None and restored.left_via is None


async def test_undo_release_fails_if_player_joined_other_team(
    session: AsyncSession, season: Season
) -> None:
    team, other = await make_team(session), await make_team(session)
    player, _ = await roster_player(session, team, season)
    await squads.release_player(session, player.id, actor_id=None, today=TODAY)
    await squads.add_player_to_team(session, player.id, other.id, actor_id=None, today=TODAY)

    with pytest.raises(AppError) as exc:
        await squads.undo_release(session, player.id, actor_id=None)
    assert exc.value.code == "PLAYER_NOT_FREE_AGENT"


async def test_undo_release_requires_release_as_last_event(
    session: AsyncSession, season: Season
) -> None:
    player = await make_player(session)
    with pytest.raises(AppError) as exc:
        await squads.undo_release(session, player.id, actor_id=None)
    assert exc.value.code == "NOTHING_TO_UNDO"


async def test_add_player_requires_free_agent(session: AsyncSession, season: Season) -> None:
    team, other = await make_team(session), await make_team(session)
    player, _ = await roster_player(session, team, season)
    with pytest.raises(AppError) as exc:
        await squads.add_player_to_team(session, player.id, other.id, actor_id=None, today=TODAY)
    assert exc.value.code == "PLAYER_NOT_FREE_AGENT"


async def test_direct_transfer_links_memberships(session: AsyncSession, season: Season) -> None:
    team, other = await make_team(session), await make_team(session)
    player, old = await roster_player(session, team, season)

    new = await squads.transfer_player(session, player.id, other.id, actor_id=None, today=TODAY)

    assert (old.left_on, old.left_via) == (TODAY, LeftVia.TRANSFER)
    assert new.team_id == other.id and new.joined_via == JoinedVia.TRANSFER
    assert new.previous_membership_id == old.id
    active = await squads.get_active_membership(session, player.id)
    assert active is not None and active.id == new.id


async def test_transfer_to_same_team_or_free_agent_fails(
    session: AsyncSession, season: Season
) -> None:
    team = await make_team(session)
    player, _ = await roster_player(session, team, season)
    with pytest.raises(AppError) as exc:
        await squads.transfer_player(session, player.id, team.id, actor_id=None, today=TODAY)
    assert exc.value.code == "SAME_TEAM"
    free = await make_player(session)
    with pytest.raises(AppError) as exc:
        await squads.transfer_player(session, free.id, team.id, actor_id=None, today=TODAY)
    assert exc.value.code == "PLAYER_IS_FREE_AGENT"


async def test_transfer_clears_lineups_in_old_team(session: AsyncSession, season: Season) -> None:
    team, other, rival = [await make_team(session) for _ in range(3)]
    player, _ = await roster_player(session, team, season)
    match = await make_match(session, await make_tournament(session, season), team, rival)
    session.add(MatchLineup(match_id=match.id, player_id=player.id, team_id=team.id))
    await session.flush()

    await squads.transfer_player(session, player.id, other.id, actor_id=None, today=TODAY)
    assert list(await session.scalars(select(MatchLineup))) == []


async def test_legionnaire_limit_on_direct_operations(session: AsyncSession, season: Season) -> None:
    team, other = await make_team(session), await make_team(session)
    await roster_player(session, team, season, is_legionnaire=True)
    second = await make_player(session, is_legionnaire=True)
    with pytest.raises(AppError) as exc:
        await squads.add_player_to_team(session, second.id, team.id, actor_id=None, today=TODAY)
    assert exc.value.code == "LEGIONNAIRE_LIMIT"

    # в другой команде легионер может быть, обычных игроков лимит не ограничивает
    await squads.add_player_to_team(session, second.id, other.id, actor_id=None, today=TODAY)
    regular = await make_player(session)
    await squads.add_player_to_team(session, regular.id, team.id, actor_id=None, today=TODAY)


async def test_undo_release_respects_legionnaire_limit(
    session: AsyncSession, season: Season
) -> None:
    team = await make_team(session)
    legionnaire, _ = await roster_player(session, team, season, is_legionnaire=True)
    await squads.release_player(session, legionnaire.id, actor_id=None, today=TODAY)
    # пока первого легионера исключили, команда заявила другого
    other = await make_player(session, is_legionnaire=True)
    await squads.add_player_to_team(session, other.id, team.id, actor_id=None, today=TODAY)

    # отмена исключения вернула бы второго легионера
    with pytest.raises(AppError) as exc:
        await squads.undo_release(session, legionnaire.id, actor_id=None)
    assert exc.value.code == "LEGIONNAIRE_LIMIT"


async def test_undo_release_in_past_season_opens_membership_in_current(
    session: AsyncSession,
) -> None:
    """Исключение в прошлом сезоне не переоткрывается: в текущем сезоне создаётся новое (2.15)."""
    previous = await make_season(
        session, year=2025, start_date=date(2025, 9, 1), end_date=date(2025, 12, 30)
    )
    team = await make_team(session)
    player = await make_player(session)
    old = await make_membership(
        session, player, team, previous, joined_on=date(2025, 9, 1)
    )
    await squads.release_player(session, player.id, actor_id=None, today=date(2025, 10, 1))
    # текущий сезон открыт
    current = await make_season(
        session, year=2026, start_date=date(2026, 2, 1), end_date=date(2026, 6, 30), is_current=True
    )

    reopened = await squads.undo_release(session, player.id, actor_id=None)

    assert reopened.id != old.id
    assert reopened.season_id == current.id
    assert reopened.team_id == team.id
    assert reopened.joined_via == JoinedVia.RETURN
    assert reopened.joined_on == current.start_date
    # старое членство осталось закрытым: исключение не отменено задним числом
    assert old.left_via == LeftVia.RELEASE and old.left_on == date(2025, 10, 1)
    active = await squads.get_active_membership(session, player.id)
    assert active is not None and active.id == reopened.id
