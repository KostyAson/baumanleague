"""Сетка кубка в БД: формирование, посев, места без игры, правка слотов (ТЗ, 3.4, задача 2.8)."""

from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError
from app.models import AuditLog, Match, TournamentTeam
from app.models.enums import MatchStatus, ProtocolStatus, SeasonHalf, TournamentType
from app.services.bracket import (
    bye_priority,
    generate_bracket,
    load_cup_teams,
    update_bracket_slot,
)
from tests.factories import make_division, make_match, make_season, make_team, make_tournament

SEASON_START = date(2026, 1, 1)
SEASON_END = date(2026, 12, 31)


async def setup_cup(session: AsyncSession, count: int, *, level: int = 1):
    """Сезон, лига и кубок на `count` команд (участники кубка = участники лиги)."""
    season = await make_season(session, year=2026, start_date=SEASON_START, end_date=SEASON_END)
    division = await make_division(session, level=level)
    teams = [await make_team(session) for _ in range(count)]
    league = await make_tournament(
        session, season, type=TournamentType.LEAGUE, division=division, teams=teams
    )
    cup = await make_tournament(session, season, type=TournamentType.CUP, teams=teams)
    return season, division, league, cup, teams


async def round_matches(session: AsyncSession, tournament_id: int, round_number: int) -> list[Match]:
    rows = await session.scalars(
        select(Match)
        .where(Match.tournament_id == tournament_id, Match.round == round_number)
        .order_by(Match.bracket_slot)
    )
    return list(rows)


async def test_generate_bracket_writes_matches_and_seeds(session: AsyncSession) -> None:
    season, division, league, cup, teams = await setup_cup(session, 22)
    plan = await generate_bracket(session, cup.id)

    assert plan.size == 32 and len(plan.byes) == 10
    matches = list(await session.scalars(select(Match).where(Match.tournament_id == cup.id)))
    assert len(matches) == 21  # N - 1 - B
    assert len([m for m in matches if m.round == 1]) == 6  # N - P/2
    assert all(m.bracket_slot is not None for m in matches)

    rows = list(
        await session.scalars(select(TournamentTeam).where(TournamentTeam.tournament_id == cup.id))
    )
    assert {r.seed for r in rows} == set(range(1, 23))
    assert sum(1 for r in rows if r.has_bye) == 10
    # команды без игры получают верхние номера посева
    assert {plan.seeds[t] for t in plan.byes} == set(range(1, 11))

    log = await session.scalar(select(AuditLog).where(AuditLog.action == "bracket.generate"))
    assert log is not None and log.entity_id == cup.id


async def test_regenerate_allowed_until_first_round_played(session: AsyncSession) -> None:
    season, division, league, cup, teams = await setup_cup(session, 8)
    await generate_bracket(session, cup.id)
    # повторная генерация без сыгранных матчей разрешена и пересоздаёт сетку
    await generate_bracket(session, cup.id)
    assert len(await round_matches(session, cup.id, 1)) == 4


async def test_generate_rejects_bad_input(session: AsyncSession) -> None:
    season, division, league, cup, teams = await setup_cup(session, 2)
    with pytest.raises(AppError) as exc:
        await generate_bracket(session, league.id)
    assert exc.value.code == "NOT_A_CUP"
    with pytest.raises(NotFoundError):
        await generate_bracket(session, -1)


async def test_byes_use_previous_season(session: AsyncSession) -> None:
    previous = await make_season(
        session,
        year=2025,
        half=SeasonHalf.AUTUMN,
        start_date=date(2025, 9, 1),
        end_date=date(2025, 12, 31),
    )
    engineers = await make_division(session, level=1)
    past_teams = [await make_team(session) for _ in range(4)]
    past_league = await make_tournament(
        session, previous, type=TournamentType.LEAGUE, division=engineers, teams=past_teams
    )
    # таблица прошлого сезона: past_teams[0] сильнее всех, дальше по порядку
    await make_match(session, past_league, past_teams[0], past_teams[1], home_score=3, away_score=0)
    await make_match(session, past_league, past_teams[0], past_teams[2], home_score=2, away_score=0)
    await make_match(session, past_league, past_teams[0], past_teams[3], home_score=1, away_score=0)
    await make_match(session, past_league, past_teams[1], past_teams[2], home_score=1, away_score=0)
    await make_match(session, past_league, past_teams[1], past_teams[3], home_score=2, away_score=0)
    await make_match(session, past_league, past_teams[2], past_teams[3], home_score=1, away_score=0)
    past_cup = await make_tournament(session, previous, type=TournamentType.CUP, teams=past_teams)
    past_league.winner_team_id = past_teams[0].id
    past_cup.winner_team_id = past_teams[1].id
    await session.flush()

    season = await make_season(session, year=2026, start_date=SEASON_START, end_date=SEASON_END)
    current_teams = past_teams + [await make_team(session) for _ in range(6)]
    await make_tournament(
        session, season, type=TournamentType.LEAGUE, division=engineers, teams=current_teams
    )
    cup = await make_tournament(session, season, type=TournamentType.CUP, teams=current_teams)

    priority = await bye_priority(session, season)
    assert priority[0] == past_teams[0].id  # победитель Лиги инженеров
    assert priority[1] == past_teams[1].id  # победитель Кубка

    loaded = await load_cup_teams(session, cup.id)
    by_id = {t.team_id: t for t in loaded}
    assert by_id[past_teams[0].id].prev_position == 1
    assert by_id[past_teams[0].id].division_level == 1

    plan = await generate_bracket(session, cup.id)
    assert plan.size == 16 and len(plan.byes) == 6
    assert past_teams[0].id in plan.byes and past_teams[1].id in plan.byes
    assert plan.seeds[past_teams[0].id] == 1
    assert plan.seeds[past_teams[1].id] == 2


async def test_update_bracket_slot_and_validation(session: AsyncSession) -> None:
    season, division, league, cup, teams = await setup_cup(session, 4)
    await generate_bracket(session, cup.id)
    match = (await round_matches(session, cup.id, 1))[0]
    home, away = match.home_team_id, match.away_team_id

    updated = await update_bracket_slot(session, match.id, away, home)
    assert (updated.home_team_id, updated.away_team_id) == (away, home)

    with pytest.raises(AppError) as exc:
        await update_bracket_slot(session, match.id, home, home)
    assert exc.value.code == "VALIDATION_ERROR"

    outsider = await make_team(session)
    with pytest.raises(NotFoundError):
        await update_bracket_slot(session, match.id, outsider.id, None)

    # не матч сетки (матч лиги без слота)
    league_match = await make_match(session, league, teams[0], teams[1])
    with pytest.raises(AppError) as exc:
        await update_bracket_slot(session, league_match.id, teams[0].id, teams[1].id)
    assert exc.value.code == "NOT_A_BRACKET_MATCH"


async def test_edit_blocked_after_first_round_started(session: AsyncSession) -> None:
    season, division, league, cup, teams = await setup_cup(session, 4)
    await generate_bracket(session, cup.id)
    match = (await round_matches(session, cup.id, 1))[0]
    match.status = MatchStatus.FINISHED
    match.protocol_status = ProtocolStatus.CLOSED
    await session.flush()

    with pytest.raises(ConflictError) as exc:
        await generate_bracket(session, cup.id)
    assert exc.value.code == "BRACKET_LOCKED"

    with pytest.raises(ConflictError) as exc:
        await update_bracket_slot(session, match.id, match.home_team_id, match.away_team_id)
    assert exc.value.code == "BRACKET_LOCKED"
