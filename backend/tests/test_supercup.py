"""Суперкубок: участники, ручная правка и победитель (ТЗ, 3.5, задача 2.10)."""

from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError
from app.models import MatchEvent, MatchLineup, Tournament, TournamentTeam
from app.models.enums import (
    EventType,
    MatchStatus,
    TechnicalResult,
    TournamentStatus,
    TournamentType,
)
from app.services import tournament_status
from app.services.protocol import (
    close_protocol,
    reopen_protocol,
    set_result,
    set_technical_result,
)
from app.services.supercup import (
    determine_supercup_participants,
    set_supercup_participants,
)
from tests.factories import (
    make_division,
    make_match,
    make_player,
    make_season,
    make_team,
    make_tournament,
)

SEASON_START = date(2026, 1, 1)
SEASON_END = date(2026, 12, 31)


async def setup_season(session: AsyncSession, *, teams: int = 2):
    season = await make_season(session, year=2026, start_date=SEASON_START, end_date=SEASON_END)
    division = await make_division(session, level=1)
    team_list = [await make_team(session) for _ in range(teams)]
    return season, division, team_list


async def finished_league(session: AsyncSession, season, division, teams, winner) -> Tournament:
    league = await make_tournament(
        session, season, type=TournamentType.LEAGUE, division=division, teams=teams
    )
    await make_match(session, league, teams[0], teams[1], home_score=1, away_score=0)
    league.status = TournamentStatus.FINISHED
    league.winner_team_id = winner.id
    await session.flush()
    return league


async def finished_cup(session: AsyncSession, season, teams, winner) -> Tournament:
    cup = await make_tournament(session, season, type=TournamentType.CUP, teams=teams)
    cup.status = TournamentStatus.FINISHED
    cup.winner_team_id = winner.id
    await session.flush()
    return cup


async def get_supercup(session: AsyncSession, season) -> Tournament | None:
    return await session.scalar(
        select(Tournament).where(
            Tournament.season_id == season.id, Tournament.type == TournamentType.SUPERCUP
        )
    )


async def test_determine_different_winners_creates_tournament_and_match(
    session: AsyncSession,
) -> None:
    season, division, teams = await setup_season(session)
    league_winner, cup_winner = teams[0], teams[1]
    await finished_league(session, season, division, teams, league_winner)
    await finished_cup(session, season, teams, cup_winner)

    match = await determine_supercup_participants(session, season.id)

    assert match.home_team_id == league_winner.id  # победитель Лиги инженеров — хозяева
    assert match.away_team_id == cup_winner.id
    assert match.status == MatchStatus.SCHEDULED
    tournament = await get_supercup(session, season)
    assert tournament is not None and tournament.id == match.tournament_id


async def test_determine_same_winner_uses_second_place(session: AsyncSession) -> None:
    season, division, teams = await setup_season(session)
    winner, second = teams[0], teams[1]
    await finished_league(session, season, division, teams, winner)
    await finished_cup(session, season, teams, winner)

    match = await determine_supercup_participants(session, season.id)

    assert match.home_team_id == winner.id
    assert match.away_team_id == second.id  # 2-е место Лиги инженеров


async def test_determine_requires_finished_tournaments(session: AsyncSession) -> None:
    season, division, teams = await setup_season(session)
    league = await finished_league(session, season, division, teams, teams[0])
    await finished_cup(session, season, teams, teams[1])
    league.status = TournamentStatus.PLANNED
    await session.flush()

    with pytest.raises(ConflictError) as exc:
        await determine_supercup_participants(session, season.id)
    assert exc.value.code == "TOURNAMENTS_NOT_FINISHED"


async def test_determine_requires_winners(session: AsyncSession) -> None:
    season, division, teams = await setup_season(session)
    league = await finished_league(session, season, division, teams, teams[0])
    await finished_cup(session, season, teams, teams[1])
    league.winner_team_id = None
    await session.flush()

    with pytest.raises(ConflictError) as exc:
        await determine_supercup_participants(session, season.id)
    assert exc.value.code == "TOURNAMENTS_NOT_FINISHED"


async def test_record_supercup_winner_on_close(session: AsyncSession) -> None:
    season, division, teams = await setup_season(session)
    match = await set_supercup_participants(session, season.id, teams[0].id, teams[1].id)

    await set_technical_result(session, match.id, TechnicalResult.HOME_WIN)
    await close_protocol(session, match.id)

    tournament = await get_supercup(session, season)
    assert tournament.winner_team_id == teams[0].id
    assert tournament.status == TournamentStatus.FINISHED


async def test_participants_are_stored_in_tournament_team(session: AsyncSession) -> None:
    """Участники суперкубка попадают в `tournament_team`: ручное назначение победителя работает."""
    season, division, teams = await setup_season(session, teams=3)
    match = await set_supercup_participants(session, season.id, teams[0].id, teams[1].id)
    tournament = await get_supercup(session, season)

    rows = list(
        await session.scalars(
            select(TournamentTeam.team_id).where(TournamentTeam.tournament_id == tournament.id)
        )
    )
    assert set(rows) == {teams[0].id, teams[1].id}

    # ручное назначение победителя суперкубка работает
    winner = await tournament_status.set_winner(session, tournament.id, teams[1].id)
    assert winner.winner_team_id == teams[1].id

    # смена участников синхронизирует `tournament_team`
    await set_supercup_participants(session, season.id, teams[2].id, teams[1].id)
    rows = list(
        await session.scalars(
            select(TournamentTeam.team_id).where(TournamentTeam.tournament_id == tournament.id)
        )
    )
    assert set(rows) == {teams[2].id, teams[1].id}


async def test_change_participants_clears_match_data(session: AsyncSession) -> None:
    """Смена участников очищает составы, события, счёт и MVP матча суперкубка."""
    season, division, teams = await setup_season(session, teams=3)
    match = await set_supercup_participants(session, season.id, teams[0].id, teams[1].id)
    player = await make_player(session)
    session.add(
        MatchLineup(match_id=match.id, player_id=player.id, team_id=teams[0].id, is_goalkeeper=True)
    )
    session.add(
        MatchEvent(match_id=match.id, team_id=teams[0].id, type=EventType.GOAL, player_id=player.id)
    )
    await set_result(session, match.id, home_score=1, away_score=0, mvp_player_id=player.id)
    await session.flush()

    updated = await set_supercup_participants(session, season.id, teams[2].id, teams[1].id)

    assert (updated.home_score, updated.away_score) == (None, None)
    assert updated.mvp_player_id is None
    assert list(await session.scalars(select(MatchLineup).where(MatchLineup.match_id == match.id))) == []
    assert list(await session.scalars(select(MatchEvent).where(MatchEvent.match_id == match.id))) == []


async def test_set_participants_updates_single_match(session: AsyncSession) -> None:
    season, division, teams = await setup_season(session, teams=3)
    first = await set_supercup_participants(session, season.id, teams[0].id, teams[1].id)

    updated = await set_supercup_participants(session, season.id, teams[2].id, teams[1].id)

    assert updated.id == first.id  # по-прежнему один матч
    assert updated.home_team_id == teams[2].id


async def test_set_participants_validation(session: AsyncSession) -> None:
    season, division, teams = await setup_season(session, teams=3)
    with pytest.raises(AppError) as exc:
        await set_supercup_participants(session, season.id, teams[0].id, teams[0].id)
    assert exc.value.code == "VALIDATION_ERROR"
    with pytest.raises(NotFoundError):
        await set_supercup_participants(session, season.id, -1, teams[1].id)


async def test_set_participants_blocked_after_close(session: AsyncSession) -> None:
    season, division, teams = await setup_season(session)
    match = await set_supercup_participants(session, season.id, teams[0].id, teams[1].id)
    await set_technical_result(session, match.id, TechnicalResult.HOME_WIN)
    await close_protocol(session, match.id)

    with pytest.raises(ConflictError) as exc:
        await set_supercup_participants(session, season.id, teams[1].id, teams[0].id)
    assert exc.value.code == "PROTOCOL_CLOSED"


async def test_reopen_retracts_supercup_winner(session: AsyncSession) -> None:
    season, division, teams = await setup_season(session)
    match = await set_supercup_participants(session, season.id, teams[0].id, teams[1].id)
    await set_technical_result(session, match.id, TechnicalResult.HOME_WIN)
    await close_protocol(session, match.id)
    tournament = await get_supercup(session, season)
    assert tournament.winner_team_id == teams[0].id

    await reopen_protocol(session, match.id)

    assert tournament.winner_team_id is None
    assert tournament.status == TournamentStatus.ONGOING
