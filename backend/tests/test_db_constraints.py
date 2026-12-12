"""Ограничения БД из раздела 9 ТЗ (сезоны, турниры, матчи). Проверяются на реальной PostgreSQL."""

from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Season, Tournament
from app.models.enums import SeasonHalf, TournamentType
from tests.factories import make_division, make_match, make_season, make_team, make_tournament
from tests.helpers import expect_integrity_error


async def test_season_unique_year_half(session: AsyncSession) -> None:
    await make_season(session, year=1990, half=SeasonHalf.SPRING)
    await expect_integrity_error(
        session, Season(
            year=1990,
            half=SeasonHalf.SPRING,
            name="dup",
            start_date=date(1990, 2, 1),
            end_date=date(1990, 6, 1),
        )
    )


async def test_only_one_current_season(session: AsyncSession) -> None:
    await make_season(session, year=1991, is_current=True)
    await expect_integrity_error(
        session, Season(
            year=1992,
            half=SeasonHalf.SPRING,
            name="x",
            start_date=date(1992, 2, 1),
            end_date=date(1992, 6, 1),
            is_current=True,
        )
    )


async def test_one_league_per_division_and_season(session: AsyncSession) -> None:
    season = await make_season(session)
    division = await make_division(session)
    await make_tournament(session, season, division=division)
    await expect_integrity_error(
        session, Tournament(
            season_id=season.id, type=TournamentType.LEAGUE, division_id=division.id, name="dup"
        )
    )


@pytest.mark.parametrize("kind", [TournamentType.CUP, TournamentType.SUPERCUP])
async def test_one_cup_and_supercup_per_season(session: AsyncSession, kind: TournamentType) -> None:
    season = await make_season(session)
    await make_tournament(session, season, type=kind)
    await expect_integrity_error(
        session, Tournament(season_id=season.id, type=kind, name="dup")
    )


async def test_league_requires_division_cup_forbids_it(session: AsyncSession) -> None:
    season = await make_season(session)
    division = await make_division(session)
    await expect_integrity_error(
        session, Tournament(season_id=season.id, type=TournamentType.LEAGUE, name="no division")
    )
    await expect_integrity_error(
        session, Tournament(
            season_id=season.id, type=TournamentType.CUP, name="cup", division_id=division.id
        )
    )


async def test_match_teams_must_differ(session: AsyncSession) -> None:
    season = await make_season(session)
    team = await make_team(session)
    tournament = await make_tournament(session, season)
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await make_match(session, tournament, team, team)
