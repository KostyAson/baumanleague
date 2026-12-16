"""Продвижение победителя по сетке кубка (ТЗ, 3.4, 3.6, задача 2.9)."""

from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.models import Match, Tournament
from app.models.enums import (
    EventType,
    MatchStatus,
    ProtocolStatus,
    TechnicalResult,
    TournamentStatus,
    TournamentType,
)
from app.services.bracket import generate_bracket, match_winner
from app.services.protocol import (
    EventInput,
    close_protocol,
    reopen_protocol,
    set_events,
    set_lineup,
    set_result,
    set_technical_result,
)
from tests.factories import (
    make_division,
    make_membership,
    make_player,
    make_season,
    make_team,
    make_tournament,
)

SEASON_START = date(2026, 1, 1)
SEASON_END = date(2026, 12, 31)


def sample_match(**kw) -> Match:
    data = {"tournament_id": 1, "round": 1, "home_team_id": 10, "away_team_id": 20, **kw}
    return Match(**data)


async def setup_cup(session: AsyncSession, count: int):
    season = await make_season(session, year=2026, start_date=SEASON_START, end_date=SEASON_END)
    division = await make_division(session, level=1)
    teams = [await make_team(session) for _ in range(count)]
    await make_tournament(
        session, season, type=TournamentType.LEAGUE, division=division, teams=teams
    )
    cup = await make_tournament(session, season, type=TournamentType.CUP, teams=teams)
    return season, cup, teams


async def round_matches(session: AsyncSession, tournament_id: int, round_number: int) -> list[Match]:
    rows = await session.scalars(
        select(Match)
        .where(Match.tournament_id == tournament_id, Match.round == round_number)
        .order_by(Match.bracket_slot)
    )
    return list(rows)


async def finish(session: AsyncSession, match: Match, result: TechnicalResult) -> None:
    await set_technical_result(session, match.id, result)
    await close_protocol(session, match.id)


async def play_penalty(
    session: AsyncSession, season, by_id: dict, match: Match, *, home_wins: bool
) -> int:
    home, away = by_id[match.home_team_id], by_id[match.away_team_id]
    home_player, away_player = await make_player(session), await make_player(session)
    await make_membership(session, home_player, home, season, joined_on=SEASON_START)
    await make_membership(session, away_player, away, season, joined_on=SEASON_START)
    await set_lineup(session, match.id, home.id, [(home_player.id, 1, True)])
    await set_lineup(session, match.id, away.id, [(away_player.id, 1, True)])
    await set_events(
        session,
        match.id,
        [EventInput(EventType.GOAL, home_player.id), EventInput(EventType.GOAL, away_player.id)],
    )
    home_pen, away_pen = (4, 3) if home_wins else (3, 4)
    await set_result(
        session, match.id, home_score=1, away_score=1, home_penalties=home_pen, away_penalties=away_pen
    )
    await close_protocol(session, match.id)
    return home.id if home_wins else away.id


# --- Чистая функция ---------------------------------------------------------------------------


def test_match_winner_by_score() -> None:
    assert match_winner(sample_match(home_score=2, away_score=1)) == 10
    assert match_winner(sample_match(home_score=0, away_score=3)) == 20
    assert match_winner(sample_match(home_score=1, away_score=1)) is None  # без пенальти


def test_match_winner_by_penalties() -> None:
    assert (
        match_winner(sample_match(home_score=1, away_score=1, home_penalties=4, away_penalties=3))
        == 10
    )
    assert (
        match_winner(sample_match(home_score=1, away_score=1, home_penalties=3, away_penalties=5))
        == 20
    )


def test_match_winner_technical_and_unknown() -> None:
    assert match_winner(sample_match(technical_result=TechnicalResult.HOME_WIN)) == 10
    assert match_winner(sample_match(technical_result=TechnicalResult.AWAY_WIN)) == 20
    assert match_winner(sample_match(technical_result=TechnicalResult.BOTH_LOSE)) is None
    assert match_winner(Match(tournament_id=1, round=1)) is None


def test_match_winner_of_walkover_returns_the_single_team() -> None:
    """Матч «без игры» (`cancelled` с одной командой) проходит эта команда (задача 4.5)."""
    assert (
        match_winner(sample_match(status=MatchStatus.CANCELLED, away_team_id=None)) == 10
    )
    assert (
        match_winner(sample_match(status=MatchStatus.CANCELLED, home_team_id=None)) == 20
    )
    # отменённый матч с двумя командами и пустой отменённый матч победителя не дают
    assert match_winner(sample_match(status=MatchStatus.CANCELLED)) is None
    assert (
        match_winner(
            sample_match(status=MatchStatus.CANCELLED, home_team_id=None, away_team_id=None)
        )
        is None
    )


# --- Продвижение по сетке ---------------------------------------------------------------------


async def test_penalty_winner_advances_to_odd_slot_as_home(session: AsyncSession) -> None:
    season, cup, teams = await setup_cup(session, 4)
    by_id = {t.id: t for t in teams}
    await generate_bracket(session, cup.id)
    first = (await round_matches(session, cup.id, 1))[0]
    assert first.bracket_slot == 1

    winner = await play_penalty(session, season, by_id, first, home_wins=True)

    final = (await round_matches(session, cup.id, 2))[0]
    assert final.home_team_id == winner  # нечётный слот -> хозяева
    assert final.away_team_id is None


async def test_winner_advances_to_even_slot_as_away(session: AsyncSession) -> None:
    season, cup, teams = await setup_cup(session, 4)
    await generate_bracket(session, cup.id)
    second = (await round_matches(session, cup.id, 1))[1]
    await finish(session, second, TechnicalResult.AWAY_WIN)

    final = (await round_matches(session, cup.id, 2))[0]
    assert final.away_team_id == second.away_team_id  # чётный слот -> гости
    assert final.home_team_id is None


async def test_both_lose_leaves_slot_empty_and_opponent_walks_over(
    session: AsyncSession,
) -> None:
    season, cup, teams = await setup_cup(session, 4)
    await generate_bracket(session, cup.id)
    first, second = await round_matches(session, cup.id, 1)

    await finish(session, first, TechnicalResult.BOTH_LOSE)
    final = (await round_matches(session, cup.id, 2))[0]
    assert final.home_team_id is None  # пара 1 не дала команду

    await finish(session, second, TechnicalResult.HOME_WIN)
    winner = second.home_team_id

    assert final.status == MatchStatus.CANCELLED  # одна команда — матч не играется
    tournament = await session.get(Tournament, cup.id)
    assert tournament.winner_team_id == winner  # команда прошла дальше без игры
    assert tournament.status == TournamentStatus.FINISHED


async def test_double_both_lose_cancels_next_match(session: AsyncSession) -> None:
    season, cup, teams = await setup_cup(session, 4)
    await generate_bracket(session, cup.id)
    first, second = await round_matches(session, cup.id, 1)

    await finish(session, first, TechnicalResult.BOTH_LOSE)
    await finish(session, second, TechnicalResult.BOTH_LOSE)

    final = (await round_matches(session, cup.id, 2))[0]
    assert final.status == MatchStatus.CANCELLED
    tournament = await session.get(Tournament, cup.id)
    assert tournament.winner_team_id is None


async def test_final_sets_tournament_winner(session: AsyncSession) -> None:
    season, cup, teams = await setup_cup(session, 2)
    await generate_bracket(session, cup.id)
    final = (await round_matches(session, cup.id, 1))[0]

    await finish(session, final, TechnicalResult.HOME_WIN)

    tournament = await session.get(Tournament, cup.id)
    assert tournament.winner_team_id == final.home_team_id
    assert tournament.status == TournamentStatus.FINISHED


async def test_reopen_clears_next_round_slot(session: AsyncSession) -> None:
    season, cup, teams = await setup_cup(session, 4)
    await generate_bracket(session, cup.id)
    first = (await round_matches(session, cup.id, 1))[0]
    await finish(session, first, TechnicalResult.HOME_WIN)
    final = (await round_matches(session, cup.id, 2))[0]
    assert final.home_team_id == first.home_team_id

    await reopen_protocol(session, first.id)

    assert final.home_team_id is None
    assert first.protocol_status == ProtocolStatus.OPEN


async def test_reopen_retracts_final_winner(session: AsyncSession) -> None:
    season, cup, teams = await setup_cup(session, 2)
    await generate_bracket(session, cup.id)
    final = (await round_matches(session, cup.id, 1))[0]
    await finish(session, final, TechnicalResult.HOME_WIN)
    tournament = await session.get(Tournament, cup.id)
    assert tournament.winner_team_id is not None

    await reopen_protocol(session, final.id)

    assert tournament.winner_team_id is None
    assert tournament.status == TournamentStatus.ONGOING


async def test_reopen_blocked_when_next_round_played(session: AsyncSession) -> None:
    season, cup, teams = await setup_cup(session, 4)
    await generate_bracket(session, cup.id)
    first = (await round_matches(session, cup.id, 1))[0]
    await finish(session, first, TechnicalResult.HOME_WIN)
    final = (await round_matches(session, cup.id, 2))[0]
    await finish(session, final, TechnicalResult.HOME_WIN)

    with pytest.raises(ConflictError) as exc:
        await reopen_protocol(session, first.id)
    assert exc.value.code == "NEXT_ROUND_PLAYED"


async def test_reopen_retracts_walkover_chain_to_final(session: AsyncSession) -> None:
    """Проход в финал без игры и повторное открытие: финал снова без команд, победитель снят."""
    season, cup, teams = await setup_cup(session, 4)
    await generate_bracket(session, cup.id)
    first, second = await round_matches(session, cup.id, 1)
    await finish(session, first, TechnicalResult.BOTH_LOSE)
    await finish(session, second, TechnicalResult.HOME_WIN)

    final = (await round_matches(session, cup.id, 2))[0]
    tournament = await session.get(Tournament, cup.id)
    assert final.status == MatchStatus.CANCELLED
    assert final.away_team_id == second.home_team_id
    assert tournament.winner_team_id == second.home_team_id
    assert tournament.status == TournamentStatus.FINISHED

    await reopen_protocol(session, second.id)

    assert final.status == MatchStatus.SCHEDULED
    assert final.home_team_id is None and final.away_team_id is None
    assert tournament.winner_team_id is None
    assert tournament.status == TournamentStatus.ONGOING


async def test_reopen_retracts_walkover_chain_through_third_round(session: AsyncSession) -> None:
    """Восемь команд: проход во второй раунд без игры, проход в финал без игры, открытие."""
    season, cup, teams = await setup_cup(session, 8)
    await generate_bracket(session, cup.id)
    first_round = await round_matches(session, cup.id, 1)
    await finish(session, first_round[0], TechnicalResult.BOTH_LOSE)
    await finish(session, first_round[1], TechnicalResult.HOME_WIN)
    await finish(session, first_round[2], TechnicalResult.BOTH_LOSE)
    await finish(session, first_round[3], TechnicalResult.HOME_WIN)

    second_round = await round_matches(session, cup.id, 2)
    assert all(m.status == MatchStatus.CANCELLED for m in second_round)
    final = (await round_matches(session, cup.id, 3))[0]
    assert final.status == MatchStatus.SCHEDULED
    assert {final.home_team_id, final.away_team_id} == {
        first_round[1].home_team_id,
        first_round[3].home_team_id,
    }

    await reopen_protocol(session, first_round[1].id)

    second_round = await round_matches(session, cup.id, 2)
    first_semi = second_round[0]
    assert first_semi.status == MatchStatus.SCHEDULED
    assert first_semi.home_team_id is None and first_semi.away_team_id is None
    assert final.home_team_id is None
    # вторая половина сетки не тронута
    assert second_round[1].status == MatchStatus.CANCELLED
    assert final.away_team_id == first_round[3].home_team_id
