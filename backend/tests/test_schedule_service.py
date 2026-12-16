"""Расписание лиги и правка матчей (ТЗ, разделы 3.7, 8)."""

from collections import Counter
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError
from app.models import AuditLog, Match, Season
from app.models.enums import MatchStatus, ProtocolStatus, TournamentStatus, TournamentType
from app.services.schedule import (
    cancel_match,
    delete_match,
    generate_league_schedule,
    postpone_match,
    round_robin,
    update_match,
)
from tests.factories import (
    make_match,
    make_season,
    make_team,
    make_tournament,
    make_user,
    make_venue,
)

START = datetime(2026, 9, 1, 12, tzinfo=UTC)


def pairs(matches: list[tuple[int, int, int]]) -> list[frozenset[int]]:
    return [frozenset((home, away)) for _, home, away in matches]


# --- round_robin, чистая логика ----------------------------------------------------------------


def test_ten_teams_single_round() -> None:
    teams = list(range(1, 11))
    matches = round_robin(teams, 1)

    assert len(matches) == 45  # C(10, 2)
    assert {round_no for round_no, *_ in matches} == set(range(1, 10))  # 9 туров
    assert len(set(pairs(matches))) == 45  # каждая пара ровно один раз
    for round_no in range(1, 10):
        playing = [team for r, home, away in matches if r == round_no for team in (home, away)]
        assert sorted(playing) == teams  # в туре каждая команда играет один раз


def test_each_pair_meets_rounds_count_times() -> None:
    matches = round_robin(list(range(1, 9)), 2)

    assert set(Counter(pairs(matches)).values()) == {2}
    assert max(round_no for round_no, *_ in matches) == 14  # 7 туров * 2 круга


def test_second_circle_swaps_home_and_away() -> None:
    teams = list(range(1, 7))
    first = round_robin(teams, 1)
    both = round_robin(teams, 2)
    second = both[len(first):]

    # во втором круге те же пары, но хозяева и гости поменялись
    assert {(home, away) for _, home, away in second} == {
        (away, home) for _, home, away in first
    }


def test_odd_teams_have_one_bye_per_round() -> None:
    teams = [1, 2, 3, 4, 5]
    matches = round_robin(teams, 1)

    assert len(matches) == 10  # C(5, 2)
    assert {round_no for round_no, *_ in matches} == set(range(1, 6))
    assert len(set(pairs(matches))) == 10
    for round_no in range(1, 6):
        playing = [team for r, home, away in matches if r == round_no for team in (home, away)]
        assert len(set(playing)) == len(playing) == 4  # одна команда отдыхает
    appearances = Counter(team for _, home, away in matches for team in (home, away))
    assert set(appearances.values()) == {4}


def test_round_robin_requires_two_teams() -> None:
    with pytest.raises(AppError) as exc:
        round_robin([1], 1)
    assert exc.value.code == "NOT_ENOUGH_TEAMS"


def test_round_robin_rejects_bad_rounds_count() -> None:
    with pytest.raises(AppError) as exc:
        round_robin([1, 2], 0)
    assert exc.value.code == "VALIDATION_ERROR"


# --- generate_league_schedule (БД) -------------------------------------------------------------


@pytest.fixture
async def season(session: AsyncSession) -> Season:
    return await make_season(session, year=2026)


async def make_league(session: AsyncSession, season: Season, count: int, *, rounds_count: int = 1):
    teams = [await make_team(session) for _ in range(count)]
    tournament = await make_tournament(session, season, teams=teams, rounds_count=rounds_count)
    return tournament, teams


async def test_generate_creates_matches_without_dates(session: AsyncSession, season: Season) -> None:
    tournament, _ = await make_league(session, season, 4)

    matches = await generate_league_schedule(session, tournament.id)

    assert len(matches) == 6  # C(4, 2)
    assert {m.round for m in matches} == {1, 2, 3}
    assert all(m.status == MatchStatus.SCHEDULED and m.scheduled_at is None for m in matches)


async def test_generate_sets_dates_by_round(session: AsyncSession, season: Season) -> None:
    tournament, _ = await make_league(session, season, 4)

    matches = await generate_league_schedule(
        session, tournament.id, start_at=START, interval_days=7
    )

    by_round = {m.round: m.scheduled_at for m in matches}
    assert by_round[1] == START
    assert by_round[2] == START + timedelta(days=7)
    assert by_round[3] == START + timedelta(days=14)


async def test_generate_respects_rounds_count(session: AsyncSession, season: Season) -> None:
    tournament, _ = await make_league(session, season, 4, rounds_count=2)

    matches = await generate_league_schedule(session, tournament.id)

    assert len(matches) == 12  # C(4, 2) * 2
    assert max(m.round for m in matches) == 6


async def test_generate_twice_conflicts(session: AsyncSession, season: Season) -> None:
    tournament, _ = await make_league(session, season, 4)
    await generate_league_schedule(session, tournament.id)

    with pytest.raises(AppError) as exc:
        await generate_league_schedule(session, tournament.id)
    assert exc.value.code == "SCHEDULE_EXISTS"


async def test_replace_regenerates_while_unplayed(session: AsyncSession, season: Season) -> None:
    tournament, _ = await make_league(session, season, 4)
    await generate_league_schedule(session, tournament.id)

    again = await generate_league_schedule(session, tournament.id, replace=True)

    assert len(again) == 6
    stored = list(
        await session.scalars(select(Match).where(Match.tournament_id == tournament.id))
    )
    assert len(stored) == 6  # старое расписание удалено


async def test_replace_blocked_after_play(session: AsyncSession, season: Season) -> None:
    tournament, _ = await make_league(session, season, 4)
    await generate_league_schedule(session, tournament.id)
    match = await session.scalar(select(Match).where(Match.tournament_id == tournament.id))
    match.home_score, match.away_score = 1, 0
    match.status = MatchStatus.FINISHED
    match.protocol_status = ProtocolStatus.CLOSED
    await session.flush()

    with pytest.raises(AppError) as exc:
        await generate_league_schedule(session, tournament.id, replace=True)
    assert exc.value.code == "SCHEDULE_EXISTS"


async def test_generate_only_for_league(session: AsyncSession, season: Season) -> None:
    cup = await make_tournament(session, season, type=TournamentType.CUP)

    with pytest.raises(AppError) as exc:
        await generate_league_schedule(session, cup.id)
    assert exc.value.code == "NOT_A_LEAGUE"


async def test_generate_unknown_tournament(session: AsyncSession, season: Season) -> None:
    with pytest.raises(NotFoundError):
        await generate_league_schedule(session, -1)


async def test_generate_requires_two_teams(session: AsyncSession, season: Season) -> None:
    tournament = await make_tournament(session, season, teams=[])

    with pytest.raises(AppError) as exc:
        await generate_league_schedule(session, tournament.id)
    assert exc.value.code == "NOT_ENOUGH_TEAMS"


async def test_generate_is_audited(session: AsyncSession, season: Season) -> None:
    tournament, _ = await make_league(session, season, 4)
    admin = await make_user(session)

    await generate_league_schedule(session, tournament.id, actor_id=admin.id)

    log = await session.scalar(select(AuditLog).where(AuditLog.action == "schedule.generate"))
    assert log is not None and log.entity_id == tournament.id and log.diff["matches"] == 6


# --- правка, перенос и отмена матча ------------------------------------------------------------


async def scheduled_match(session: AsyncSession, season: Season) -> Match:
    tournament, _ = await make_league(session, season, 4)
    await generate_league_schedule(session, tournament.id)
    return await session.scalar(select(Match).where(Match.tournament_id == tournament.id))


async def test_update_match_edits_fields(session: AsyncSession, season: Season) -> None:
    match = await scheduled_match(session, season)
    venue = await make_venue(session)
    new_date = datetime(2026, 10, 5, 18, tzinfo=UTC)

    updated = await update_match(
        session, match.id, scheduled_at=new_date, venue_id=venue.id, round=3
    )

    assert updated.scheduled_at == new_date
    assert updated.venue_id == venue.id
    assert updated.round == 3


async def test_update_match_sets_and_clears_venue(session: AsyncSession, season: Season) -> None:
    match = await scheduled_match(session, season)
    venue = await make_venue(session)

    await update_match(session, match.id, venue_id=venue.id)
    cleared = await update_match(session, match.id, venue_id=None)

    assert cleared.venue_id is None


async def test_update_match_unknown_venue(session: AsyncSession, season: Season) -> None:
    match = await scheduled_match(session, season)

    with pytest.raises(NotFoundError) as exc:
        await update_match(session, match.id, venue_id=-1)
    assert exc.value.code == "VENUE_NOT_FOUND"


async def test_update_match_rejects_bad_round(session: AsyncSession, season: Season) -> None:
    match = await scheduled_match(session, season)

    with pytest.raises(AppError) as exc:
        await update_match(session, match.id, round=0)
    assert exc.value.code == "VALIDATION_ERROR"


async def test_update_match_rejects_bad_date(session: AsyncSession, season: Season) -> None:
    match = await scheduled_match(session, season)

    with pytest.raises(AppError) as exc:
        await update_match(session, match.id, scheduled_at="не дата")
    assert exc.value.code == "VALIDATION_ERROR"


async def test_update_match_not_found(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await update_match(session, -1, round=2)


async def test_update_match_is_audited(session: AsyncSession, season: Season) -> None:
    match = await scheduled_match(session, season)
    admin = await make_user(session)

    await update_match(session, match.id, round=2, actor_id=admin.id)

    log = await session.scalar(select(AuditLog).where(AuditLog.action == "match.update"))
    assert log is not None and log.entity_id == match.id and log.diff["round"] == 2


async def test_postpone_match(session: AsyncSession, season: Season) -> None:
    match = await scheduled_match(session, season)
    new_date = datetime(2026, 11, 1, 12, tzinfo=UTC)

    updated = await postpone_match(session, match.id, new_date)

    assert updated.status == MatchStatus.POSTPONED
    assert updated.scheduled_at == new_date


async def test_cancel_match(session: AsyncSession, season: Season) -> None:
    match = await scheduled_match(session, season)

    updated = await cancel_match(session, match.id)

    assert updated.status == MatchStatus.CANCELLED


async def test_closed_protocol_blocks_match_edits(session: AsyncSession, season: Season) -> None:
    tournament, teams = await make_league(session, season, 2)
    match = await make_match(session, tournament, teams[0], teams[1], home_score=1, away_score=0)
    assert match.protocol_status == ProtocolStatus.CLOSED

    for call in (
        lambda: update_match(session, match.id, round=2),
        lambda: postpone_match(session, match.id),
        lambda: cancel_match(session, match.id),
    ):
        with pytest.raises(AppError) as exc:
            await call()
        assert exc.value.code == "PROTOCOL_CLOSED"


# --- delete_match (этап 3 fix_plan: 3.8) -----------------------------------------------------


async def test_delete_scheduled_match(session: AsyncSession, season: Season) -> None:
    tournament, teams = await make_league(session, season, 2)
    match = await make_match(session, tournament, teams[0], teams[1])

    await delete_match(session, match.id)

    assert await session.get(Match, match.id) is None
    log = await session.scalar(select(AuditLog).where(AuditLog.action == "match.delete"))
    assert log is not None and log.entity_id == match.id


async def test_delete_match_rejects_closed_and_finished(
    session: AsyncSession, season: Season
) -> None:
    tournament, teams = await make_league(session, season, 2)
    played = await make_match(session, tournament, teams[0], teams[1], home_score=1, away_score=0)
    with pytest.raises(AppError) as exc:
        await delete_match(session, played.id)
    assert exc.value.code == "PROTOCOL_CLOSED"

    tournament.status = TournamentStatus.FINISHED
    scheduled = await make_match(session, tournament, teams[0], teams[1], round=2)
    with pytest.raises(ConflictError) as finished:
        await delete_match(session, scheduled.id)
    assert finished.value.code == "TOURNAMENT_FINISHED"
