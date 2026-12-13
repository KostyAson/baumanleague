"""Турниры (лига, кубок, суперкубок) и участники (ТЗ, 2.1)."""

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFoundError
from app.models import AuditLog, Season, User
from app.models.enums import TournamentStatus, TournamentType, UserRole
from app.services import tournaments
from app.services.tournaments import (
    add_all_league_teams_to_cup,
    add_tournament_team,
    create_cup,
    create_league,
    create_supercup,
    create_tournament,
    get_tournament_team,
    remove_tournament_team,
    update_tournament,
    update_tournament_team,
)
from tests.factories import make_division, make_season, make_team


@pytest.fixture
async def season(session: AsyncSession) -> Season:
    return await make_season(session)


async def test_create_league_uses_division_name(session: AsyncSession, season: Season) -> None:
    division = await make_division(session, level=1)
    league = await create_league(session, season.id, division_id=division.id)
    assert (league.type, league.division_id, league.name, league.rounds_count) == (
        TournamentType.LEAGUE,
        division.id,
        division.name,
        1,
    )


async def test_create_league_requires_division(session: AsyncSession, season: Season) -> None:
    with pytest.raises(AppError) as exc:
        await create_tournament(session, season.id, TournamentType.LEAGUE)
    assert exc.value.code == "DIVISION_REQUIRED"


async def test_create_league_unknown_division(session: AsyncSession, season: Season) -> None:
    with pytest.raises(NotFoundError) as exc:
        await create_league(session, season.id, division_id=-1)
    assert exc.value.code == "DIVISION_NOT_FOUND"


async def test_league_unique_per_division(session: AsyncSession, season: Season) -> None:
    division = await make_division(session, level=1)
    await create_league(session, season.id, division_id=division.id)
    with pytest.raises(AppError) as exc:
        await create_league(session, season.id, division_id=division.id)
    assert exc.value.code == "LEAGUE_EXISTS"


async def test_two_leagues_need_two_divisions(session: AsyncSession, season: Season) -> None:
    first = await make_division(session, level=1)
    second = await make_division(session, level=2)
    await create_league(session, season.id, division_id=first.id)
    league = await create_league(session, season.id, division_id=second.id, rounds_count=2)
    assert league.rounds_count == 2


async def test_create_cup_and_supercup_defaults(session: AsyncSession, season: Season) -> None:
    cup = await create_cup(session, season.id)
    supercup = await create_supercup(session, season.id)
    assert cup.type == TournamentType.CUP
    assert cup.name == tournaments.DEFAULT_CUP_NAME
    assert supercup.type == TournamentType.SUPERCUP
    assert supercup.name == tournaments.DEFAULT_SUPERCUP_NAME


async def test_only_one_cup_and_one_supercup_per_season(
    session: AsyncSession, season: Season
) -> None:
    await create_cup(session, season.id)
    with pytest.raises(AppError) as exc:
        await create_cup(session, season.id)
    assert exc.value.code == "CUP_EXISTS"

    await create_supercup(session, season.id)
    with pytest.raises(AppError) as exc:
        await create_supercup(session, season.id)
    assert exc.value.code == "SUPERCUP_EXISTS"


async def test_cup_cannot_have_division(session: AsyncSession, season: Season) -> None:
    division = await make_division(session, level=1)
    with pytest.raises(AppError) as exc:
        await create_tournament(session, season.id, TournamentType.CUP, division_id=division.id)
    assert exc.value.code == "DIVISION_NOT_ALLOWED"


async def test_rounds_count_must_be_positive(session: AsyncSession, season: Season) -> None:
    with pytest.raises(AppError) as exc:
        await create_cup(session, season.id, rounds_count=0)
    assert exc.value.code == "VALIDATION_ERROR"


async def test_create_tournament_unknown_season(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError) as exc:
        await create_cup(session, -1)
    assert exc.value.code == "SEASON_NOT_FOUND"


async def test_update_tournament(session: AsyncSession, season: Season) -> None:
    division = await make_division(session, level=1)
    league = await create_league(session, season.id, division_id=division.id)

    updated = await update_tournament(
        session, league.id, name="Новая лига", rounds_count=2, status=TournamentStatus.ONGOING
    )
    assert (updated.name, updated.rounds_count, updated.status) == (
        "Новая лига",
        2,
        TournamentStatus.ONGOING,
    )
    with pytest.raises(AppError) as exc:
        await update_tournament(session, league.id, rounds_count=0)
    assert exc.value.code == "VALIDATION_ERROR"
    with pytest.raises(NotFoundError):
        await update_tournament(session, -1, name="X")


async def test_add_and_remove_tournament_team(session: AsyncSession, season: Season) -> None:
    division = await make_division(session, level=1)
    league = await create_league(session, season.id, division_id=division.id)
    team = await make_team(session)

    row = await add_tournament_team(session, league.id, team.id, seed=1, has_bye=True)
    assert (row.team_id, row.seed, row.has_bye) == (team.id, 1, True)
    with pytest.raises(AppError) as exc:
        await add_tournament_team(session, league.id, team.id)
    assert exc.value.code == "TEAM_ALREADY_IN_TOURNAMENT"

    await remove_tournament_team(session, league.id, team.id)
    with pytest.raises(NotFoundError):
        await get_tournament_team(session, league.id, team.id)


async def test_add_tournament_team_errors(session: AsyncSession, season: Season) -> None:
    division = await make_division(session, level=1)
    league = await create_league(session, season.id, division_id=division.id)
    with pytest.raises(NotFoundError) as exc:
        await add_tournament_team(session, league.id, -1)
    assert exc.value.code == "TEAM_NOT_FOUND"
    with pytest.raises(NotFoundError) as exc:
        await add_tournament_team(session, -1, 1)
    assert exc.value.code == "TOURNAMENT_NOT_FOUND"


async def test_team_cannot_be_in_two_leagues_of_season(
    session: AsyncSession, season: Season
) -> None:
    first = await make_division(session, level=1)
    second = await make_division(session, level=2)
    league1 = await create_league(session, season.id, division_id=first.id)
    league2 = await create_league(session, season.id, division_id=second.id)
    team = await make_team(session)

    await add_tournament_team(session, league1.id, team.id)
    with pytest.raises(AppError) as exc:
        await add_tournament_team(session, league2.id, team.id)
    assert exc.value.code == "TEAM_ALREADY_IN_LEAGUE"


async def test_team_can_be_in_league_cup_and_other_season(
    session: AsyncSession, season: Season
) -> None:
    division = await make_division(session, level=1)
    league = await create_league(session, season.id, division_id=division.id)
    cup = await create_cup(session, season.id)
    team = await make_team(session)

    await add_tournament_team(session, league.id, team.id)
    await add_tournament_team(session, cup.id, team.id)  # кубок не мешает лиге

    other_season = await make_season(session)
    other_division = await make_division(session, level=2)
    other_league = await create_league(session, other_season.id, division_id=other_division.id)
    await add_tournament_team(session, other_league.id, team.id)  # другой сезон — можно


async def test_update_tiebreak_override(session: AsyncSession, season: Season) -> None:
    division = await make_division(session, level=1)
    league = await create_league(session, season.id, division_id=division.id)
    team = await make_team(session)
    await add_tournament_team(session, league.id, team.id)

    row = await update_tournament_team(session, league.id, team.id, tiebreak_override=5)
    assert row.tiebreak_override == 5
    row = await update_tournament_team(
        session, league.id, team.id, tiebreak_override=None, seed=3, has_bye=True
    )
    assert (row.tiebreak_override, row.seed, row.has_bye) == (None, 3, True)
    with pytest.raises(NotFoundError):
        await update_tournament_team(session, league.id, -1, tiebreak_override=1)


async def test_add_all_league_teams_to_cup(session: AsyncSession, season: Season) -> None:
    first = await make_division(session, level=1)
    second = await make_division(session, level=2)
    league1 = await create_league(session, season.id, division_id=first.id)
    league2 = await create_league(session, season.id, division_id=second.id)
    team1, team2, team3 = await make_team(session), await make_team(session), await make_team(session)

    await add_tournament_team(session, league1.id, team1.id)
    await add_tournament_team(session, league1.id, team2.id)
    await add_tournament_team(session, league2.id, team3.id)

    cup = await create_cup(session, season.id)
    added = await add_all_league_teams_to_cup(session, cup.id)
    assert {row.team_id for row in added} == {team1.id, team2.id, team3.id}
    # повторный вызов ничего не добавляет
    assert await add_all_league_teams_to_cup(session, cup.id) == []


async def test_add_all_league_teams_requires_cup(session: AsyncSession, season: Season) -> None:
    division = await make_division(session, level=1)
    league = await create_league(session, season.id, division_id=division.id)
    with pytest.raises(AppError) as exc:
        await add_all_league_teams_to_cup(session, league.id)
    assert exc.value.code == "NOT_A_CUP"


async def test_tournament_actions_are_audited(session: AsyncSession, season: Season) -> None:
    admin = User(login="adm-tournament", password_hash="x", role=UserRole.ADMIN)
    session.add(admin)
    await session.flush()

    division = await make_division(session, level=1)
    league = await create_league(session, season.id, division_id=division.id, actor_id=admin.id)
    await update_tournament(session, league.id, status=TournamentStatus.ONGOING, actor_id=admin.id)
    team = await make_team(session)
    await add_tournament_team(session, league.id, team.id, actor_id=admin.id)
    await update_tournament_team(
        session, league.id, team.id, tiebreak_override=2, actor_id=admin.id
    )
    await remove_tournament_team(session, league.id, team.id, actor_id=admin.id)

    cup = await create_cup(session, season.id, actor_id=admin.id)
    await add_all_league_teams_to_cup(session, cup.id, actor_id=admin.id)

    actions = set(
        await session.scalars(select(AuditLog.action).where(AuditLog.user_id == admin.id))
    )
    assert {
        "tournament.create",
        "tournament.update",
        "tournament_team.add",
        "tournament_team.update",
        "tournament_team.remove",
        "tournament_team.add_league_teams",
    } <= actions