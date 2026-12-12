"""Таблица лиги из данных БД."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFoundError
from app.models import TournamentTeam
from app.models.enums import MatchStatus, TechnicalResult, TournamentType
from app.services.standings import get_standings
from tests.factories import make_match, make_season, make_team, make_tournament


async def test_get_standings_from_matches(session: AsyncSession) -> None:
    season = await make_season(session)
    a, b, c = [await make_team(session) for _ in range(3)]
    league = await make_tournament(session, season, teams=[a, b, c])
    await make_match(session, league, a, b, home_score=2, away_score=0)
    await make_match(session, league, b, c, home_score=1, away_score=1, round=2)
    # не сыгранный и перенесённый матчи не учитываются
    await make_match(session, league, c, a, round=3)
    await make_match(session, league, c, a, round=3, status=MatchStatus.POSTPONED)

    rows = await get_standings(session, league.id)

    assert [r.team_id for r in rows] == [a.id, c.id, b.id]
    assert [r.points for r in rows] == [3, 1, 1]
    assert rows[0].form == ["W"]


async def test_get_standings_technical_result_and_override(session: AsyncSession) -> None:
    season = await make_season(session)
    a, b = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, teams=[a, b])
    await make_match(
        session, league, a, b, home_score=0, away_score=0, technical_result=TechnicalResult.AWAY_WIN
    )
    rows = await get_standings(session, league.id)
    assert [r.team_id for r in rows] == [b.id, a.id]
    assert (rows[0].goals_for, rows[0].goals_against, rows[0].points) == (5, 0, 3)

    # ручное решение админа влияет только при полном равенстве по всем критериям
    participant = await session.get(TournamentTeam, (league.id, a.id))
    assert participant is not None
    participant.tiebreak_override = 1
    await session.flush()
    rows = await get_standings(session, league.id)
    assert rows[0].team_id == b.id


async def test_get_standings_includes_unregistered_team_with_matches(session: AsyncSession) -> None:
    season = await make_season(session)
    a, b = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, teams=[a])
    await make_match(session, league, a, b, home_score=1, away_score=0)
    rows = await get_standings(session, league.id)
    assert {r.team_id for r in rows} == {a.id, b.id}


async def test_get_standings_errors(session: AsyncSession) -> None:
    season = await make_season(session)
    cup = await make_tournament(session, season, type=TournamentType.CUP)
    with pytest.raises(AppError) as exc:
        await get_standings(session, cup.id)
    assert exc.value.code == "NOT_A_LEAGUE"
    with pytest.raises(NotFoundError):
        await get_standings(session, -1)
