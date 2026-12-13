"""История перемещений, титулы, личные награды и трофеи команды (ТЗ, 6.6, 7, задача 2.12)."""

from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.models import AuditLog, MatchLineup, SquadMembership
from app.models.enums import JoinedVia, LeftVia, TournamentStatus
from app.services import history
from tests.factories import (
    make_award_type,
    make_division,
    make_match,
    make_membership,
    make_player,
    make_season,
    make_team,
    make_tournament,
)

D1 = date(2026, 2, 1)
D2 = date(2026, 3, 1)
D3 = date(2026, 4, 1)


async def test_first_membership_is_join(session: AsyncSession) -> None:
    season = await make_season(session)
    player = await make_player(session, last_name="Первый")
    team = await make_team(session, name="Команда А")
    await make_membership(
        session, player, team, season, joined_on=D1, joined_via=JoinedVia.NEW_PLAYER
    )

    events = await history.get_player_history(session, player.id)
    assert len(events) == 1
    event = events[0]
    assert event.type == history.HistoryEventType.JOINED
    assert event.date == D1
    assert event.from_team is None
    assert (event.to_team.id, event.to_team.name) == (team.id, "Команда А")


async def test_transfer_event_uses_previous_membership(session: AsyncSession) -> None:
    season = await make_season(session)
    player = await make_player(session)
    team_a = await make_team(session, name="A")
    team_b = await make_team(session, name="B")
    first = await make_membership(
        session,
        player,
        team_a,
        season,
        joined_on=D1,
        left_on=D2,
        joined_via=JoinedVia.INITIAL,
        left_via=LeftVia.TRANSFER,
    )
    session.add(
        SquadMembership(
            player_id=player.id,
            team_id=team_b.id,
            season_id=season.id,
            joined_on=D2,
            joined_via=JoinedVia.TRANSFER,
            previous_membership_id=first.id,
        )
    )
    await session.flush()

    events = await history.get_player_history(session, player.id)
    transfer = [e for e in events if e.type == history.HistoryEventType.TRANSFER]
    assert len(transfer) == 1
    assert transfer[0].from_team.name == "A"
    assert transfer[0].to_team.name == "B"
    # left_via = transfer у прежнего членства отдельного события не создаёт
    assert all(e.type != history.HistoryEventType.RELEASED for e in events)


async def test_release_and_return_events(session: AsyncSession) -> None:
    season = await make_season(session)
    player = await make_player(session)
    team = await make_team(session, name="Команда")
    await make_membership(
        session,
        player,
        team,
        season,
        joined_on=D1,
        left_on=D2,
        joined_via=JoinedVia.INITIAL,
        left_via=LeftVia.RELEASE,
    )
    await make_membership(session, player, team, season, joined_on=D3, joined_via=JoinedVia.RETURN)

    events = await history.get_player_history(session, player.id)
    assert [(e.date, e.type) for e in events] == [
        (D1, history.HistoryEventType.JOINED),
        (D2, history.HistoryEventType.RELEASED),
        (D3, history.HistoryEventType.RETURNED),
    ]
    released, returned = events[1], events[2]
    assert released.from_team.name == "Команда" and released.to_team is None
    assert returned.from_team is None and returned.to_team.name == "Команда"


async def test_carried_over_and_season_end_are_hidden(session: AsyncSession) -> None:
    season = await make_season(session)
    player = await make_player(session)
    team = await make_team(session)
    await make_membership(
        session,
        player,
        team,
        season,
        joined_on=D1,
        left_on=D2,
        joined_via=JoinedVia.CARRIED_OVER,
        left_via=LeftVia.SEASON_END,
    )
    assert await history.get_player_history(session, player.id) == []


async def _league_with_winner(session: AsyncSession, *, winner, other):
    season = await make_season(session)
    division = await make_division(session, level=1)
    tournament = await make_tournament(
        session, season, division=division, teams=[winner, other]
    )
    tournament.winner_team_id = winner.id
    tournament.status = TournamentStatus.FINISHED
    await session.flush()
    return season, tournament


async def test_player_titles_only_for_winner_team_he_played(session: AsyncSession) -> None:
    winner = await make_team(session)
    other = await make_team(session)
    player = await make_player(session)
    season, tournament = await _league_with_winner(session, winner=winner, other=other)
    match = await make_match(session, tournament, winner, other, home_score=1, away_score=0)
    session.add(
        MatchLineup(match_id=match.id, player_id=player.id, team_id=winner.id, is_goalkeeper=False)
    )
    await session.flush()

    titles = await history.get_player_titles(session, player.id)
    assert [t.tournament_id for t in titles] == [tournament.id]
    assert (titles[0].team_id, titles[0].team_name) == (winner.id, winner.name)
    assert titles[0].season_name == season.name


async def test_player_has_no_title_without_appearing(session: AsyncSession) -> None:
    winner = await make_team(session)
    other = await make_team(session)
    player = await make_player(session)
    _, tournament = await _league_with_winner(session, winner=winner, other=other)
    await make_match(session, tournament, winner, other, home_score=1, away_score=0)
    assert await history.get_player_titles(session, player.id) == []


async def test_played_for_losing_team_is_not_a_title(session: AsyncSession) -> None:
    winner = await make_team(session)
    other = await make_team(session)
    player = await make_player(session)
    _, tournament = await _league_with_winner(session, winner=winner, other=other)
    match = await make_match(session, tournament, winner, other, home_score=1, away_score=0)
    session.add(
        MatchLineup(match_id=match.id, player_id=player.id, team_id=other.id, is_goalkeeper=False)
    )
    await session.flush()
    assert await history.get_player_titles(session, player.id) == []


async def test_team_trophies(session: AsyncSession) -> None:
    winner = await make_team(session)
    other = await make_team(session)
    _, tournament = await _league_with_winner(session, winner=winner, other=other)
    trophies = await history.get_team_trophies(session, winner.id)
    assert [t.tournament_id for t in trophies] == [tournament.id]
    assert trophies[0].team_name == winner.name
    assert await history.get_team_trophies(session, other.id) == []


async def test_team_trophies_unknown_team(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await history.get_team_trophies(session, 999_999)



async def test_player_award_crud_and_lists(session: AsyncSession) -> None:
    season = await make_season(session)
    player = await make_player(session)
    award_type = await make_award_type(session, name="MVP сезона")

    award = await history.create_player_award(
        session, award_type_id=award_type.id, season_id=season.id, player_id=player.id
    )
    assert award.id is not None
    actions = set(await session.scalars(select(AuditLog.action)))
    assert "player_award.create" in actions

    assert [a.id for a in await history.get_player_awards(session, player.id)] == [award.id]
    assert [a.id for a in await history.get_season_awards(session, season.id)] == [award.id]

    await history.update_player_award(session, award.id, team_id=None)
    await history.delete_player_award(session, award.id)
    assert await history.get_player_awards(session, player.id) == []


async def test_player_award_validates_references(session: AsyncSession) -> None:
    season = await make_season(session)
    player = await make_player(session)
    award_type = await make_award_type(session)
    with pytest.raises(NotFoundError):
        await history.create_player_award(
            session, award_type_id=999_999, season_id=season.id, player_id=player.id
        )
    with pytest.raises(NotFoundError):
        await history.create_player_award(
            session, award_type_id=award_type.id, season_id=999_999, player_id=player.id
        )
    with pytest.raises(NotFoundError):
        await history.create_player_award(
            session, award_type_id=award_type.id, season_id=season.id, player_id=999_999
        )


async def test_player_award_can_reference_tournament_and_clear_it(session: AsyncSession) -> None:
    season = await make_season(session)
    player = await make_player(session)
    award_type = await make_award_type(session)
    division = await make_division(session, level=1)
    tournament = await make_tournament(session, season, division=division)

    award = await history.create_player_award(
        session,
        award_type_id=award_type.id,
        season_id=season.id,
        player_id=player.id,
        tournament_id=tournament.id,
    )
    assert award.tournament_id == tournament.id
    await history.update_player_award(session, award.id, tournament_id=None)
    assert award.tournament_id is None

