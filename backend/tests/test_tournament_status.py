"""Статус турниров и победители (ТЗ, 3.3–3.5, задача 2.11)."""

from datetime import date

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.models import Tournament
from app.models.enums import MatchStatus, TechnicalResult, TournamentStatus, TournamentType
from app.services.protocol import close_protocol, reopen_protocol, set_technical_result
from app.services.tournament_status import finish_tournament, set_winner
from tests.factories import make_division, make_match, make_season, make_team, make_tournament

SEASON_START = date(2026, 1, 1)
SEASON_END = date(2026, 12, 31)


async def setup_league(session: AsyncSession, *, count: int = 2):
    season = await make_season(session, year=2026, start_date=SEASON_START, end_date=SEASON_END)
    division = await make_division(session, level=1)
    teams = [await make_team(session) for _ in range(count)]
    league = await make_tournament(
        session, season, type=TournamentType.LEAGUE, division=division, teams=teams
    )
    return season, division, teams, league


async def finish(session: AsyncSession, match, result: TechnicalResult) -> None:
    await set_technical_result(session, match.id, result)
    await close_protocol(session, match.id)


async def test_closing_match_turns_planned_into_ongoing(session: AsyncSession) -> None:
    season, division, teams, league = await setup_league(session)
    first = await make_match(session, league, teams[0], teams[1])
    await make_match(session, league, teams[1], teams[0], round=2)

    await finish(session, first, TechnicalResult.HOME_WIN)

    tournament = await session.get(Tournament, league.id)
    assert tournament.status == TournamentStatus.ONGOING
    assert tournament.winner_team_id is None  # ещё есть несыгранный матч


async def test_league_finishes_when_all_matches_done(session: AsyncSession) -> None:
    season, division, teams, league = await setup_league(session)
    match = await make_match(session, league, teams[0], teams[1])

    await finish(session, match, TechnicalResult.HOME_WIN)

    tournament = await session.get(Tournament, league.id)
    assert tournament.status == TournamentStatus.FINISHED
    assert tournament.winner_team_id == teams[0].id  # 1-е место таблицы


async def test_reopen_returns_ongoing_and_clears_winner(session: AsyncSession) -> None:
    season, division, teams, league = await setup_league(session)
    match = await make_match(session, league, teams[0], teams[1])
    await finish(session, match, TechnicalResult.HOME_WIN)
    tournament = await session.get(Tournament, league.id)
    assert tournament.status == TournamentStatus.FINISHED

    await reopen_protocol(session, match.id)

    assert tournament.status == TournamentStatus.ONGOING
    assert tournament.winner_team_id is None


async def test_finish_tournament_manual_league(session: AsyncSession) -> None:
    season, division, teams, league = await setup_league(session)
    await make_match(session, league, teams[0], teams[1], home_score=2, away_score=0)
    await make_match(session, league, teams[1], teams[0], round=2)  # несыгранный

    tournament = await finish_tournament(session, league.id)

    assert tournament.status == TournamentStatus.FINISHED
    assert tournament.winner_team_id == teams[0].id


async def test_finish_tournament_manual_cup(session: AsyncSession) -> None:
    season, division, teams, league = await setup_league(session)
    cup = await make_tournament(session, season, type=TournamentType.CUP, teams=teams)
    await make_match(session, cup, teams[0], teams[1], home_score=3, away_score=1)

    tournament = await finish_tournament(session, cup.id)

    assert tournament.status == TournamentStatus.FINISHED
    assert tournament.winner_team_id == teams[0].id


async def test_finish_tournament_manual_supercup(session: AsyncSession) -> None:
    season, division, teams, league = await setup_league(session)
    supercup = await make_tournament(session, season, type=TournamentType.SUPERCUP, teams=teams)
    await make_match(session, supercup, teams[0], teams[1], home_score=2, away_score=1)

    tournament = await finish_tournament(session, supercup.id)

    assert tournament.status == TournamentStatus.FINISHED
    assert tournament.winner_team_id == teams[0].id


async def test_set_winner_manual(session: AsyncSession) -> None:
    season, division, teams, league = await setup_league(session)

    tournament = await set_winner(session, league.id, teams[1].id)
    assert tournament.winner_team_id == teams[1].id

    outsider = await make_team(session)
    with pytest.raises(NotFoundError) as exc:
        await set_winner(session, league.id, outsider.id)
    assert exc.value.code == "TOURNAMENT_TEAM_NOT_FOUND"
