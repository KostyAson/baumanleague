"""Протокол матча: составы, события, счёт, закрытие и судьи (ТЗ, раздел 8)."""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import (
    AppError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.models import AuditLog, MatchEvent, MatchLineup, MatchReferee
from app.models.enums import (
    EventType,
    LeftVia,
    MatchStatus,
    ProtocolStatus,
    TechnicalResult,
    TournamentType,
    UserRole,
)
from app.services.protocol import (
    EventInput,
    assign_referee,
    close_protocol,
    ensure_referee_assigned,
    reopen_protocol,
    set_events,
    set_lineup,
    set_result,
    set_technical_result,
    unassign_referee,
)
from tests.factories import (
    make_match,
    make_membership,
    make_player,
    make_season,
    make_team,
    make_tournament,
    make_user,
)

SEASON_START = date(2026, 1, 1)
SEASON_END = date(2026, 12, 31)
# 2026-05-01 12:00 UTC = 15:00 в Москве, дата матча — 2026-05-01
MATCH_DATE = datetime(2026, 5, 1, 12, tzinfo=UTC)
FUTURE = datetime(2999, 1, 1, 12, tzinfo=UTC)
PAST = datetime(2000, 1, 1, 12, tzinfo=UTC)
# Матч уже начался, но дата матча внутри сезона — для проверок состава
PAST_IN_SEASON = datetime(2026, 4, 1, 12, tzinfo=UTC)


async def make_match_with_teams(
    session: AsyncSession,
    *,
    tournament_type: TournamentType = TournamentType.LEAGUE,
    scheduled_at: datetime | None = MATCH_DATE,
):
    """Сезон, две команды, турнир и несыгранный матч между ними."""
    season = await make_season(
        session, year=2026, start_date=SEASON_START, end_date=SEASON_END
    )
    home = await make_team(session)
    away = await make_team(session)
    tournament = await make_tournament(session, season, type=tournament_type, teams=[home, away])
    match = await make_match(session, tournament, home, away, scheduled_at=scheduled_at)
    return match, home, away, season, tournament


async def add_members(session: AsyncSession, team, season, count: int):
    """Создаёт игроков и открытые членства в команде с начала сезона."""
    players = [await make_player(session) for _ in range(count)]
    for player in players:
        await make_membership(session, player, team, season, joined_on=SEASON_START)
    return players


async def with_lineups(session: AsyncSession, match, home, away, season):
    """Готовый протокол: по два игрока (один вратарь) в каждой команде."""
    home_players = await add_members(session, home, season, 2)
    away_players = await add_members(session, away, season, 2)
    await set_lineup(
        session,
        match.id,
        home.id,
        [(home_players[0].id, 1, True), (home_players[1].id, 2, False)],
    )
    await set_lineup(
        session,
        match.id,
        away.id,
        [(away_players[0].id, 1, True), (away_players[1].id, 2, False)],
    )
    return home_players, away_players


async def set_up_playable(session: AsyncSession, *, tournament_type: TournamentType = TournamentType.LEAGUE):
    """Матч с обоими составами: счёт и события можно выставить и закрыть протокол."""
    match, home, away, season, tournament = await make_match_with_teams(
        session, tournament_type=tournament_type
    )
    home_players, away_players = await with_lineups(session, match, home, away, season)
    return match, home, away, tournament, home_players, away_players


# --- 2.5 Состав на матч -----------------------------------------------------------------------


async def test_set_lineup_replaces_team_lineup(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)
    gk, other, third = await add_members(session, home, season, 3)

    lineup = await set_lineup(
        session, match.id, home.id, [(gk.id, 1, True), (other.id, 2, False)]
    )
    assert {(row.player_id, row.shirt_number, row.is_goalkeeper) for row in lineup} == {
        (gk.id, 1, True),
        (other.id, 2, False),
    }

    # повторный вызов заменяет состав целиком
    await set_lineup(session, match.id, home.id, [(gk.id, 1, True), (third.id, 7, False)])
    stored = list(
        await session.scalars(
            select(MatchLineup).where(
                MatchLineup.match_id == match.id, MatchLineup.team_id == home.id
            )
        )
    )
    assert {row.player_id for row in stored} == {gk.id, third.id}


async def test_set_lineup_rejects_player_from_other_team(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)
    gk = (await add_members(session, home, season, 1))[0]
    away_player = (await add_members(session, away, season, 1))[0]

    with pytest.raises(AppError) as exc:
        await set_lineup(
            session, match.id, home.id, [(gk.id, 1, True), (away_player.id, 2, False)]
        )
    assert exc.value.code == "PLAYER_NOT_IN_TEAM"


async def test_set_lineup_rejects_free_agent(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)
    gk = (await add_members(session, home, season, 1))[0]
    free = await make_player(session)

    with pytest.raises(AppError) as exc:
        await set_lineup(session, match.id, home.id, [(free.id, 1, False), (gk.id, 2, True)])
    assert exc.value.code == "PLAYER_NOT_IN_TEAM"


async def test_set_lineup_rejects_released_player(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)
    gk = (await add_members(session, home, season, 1))[0]
    released = await make_player(session)
    # исключён 2026-04-01, матч 2026-05-01 — в команде на дату матча не состоит
    await make_membership(
        session,
        released,
        home,
        season,
        joined_on=SEASON_START,
        left_on=date(2026, 4, 1),
        left_via=LeftVia.RELEASE,
    )

    with pytest.raises(AppError) as exc:
        await set_lineup(
            session, match.id, home.id, [(released.id, 1, False), (gk.id, 2, True)]
        )
    assert exc.value.code == "PLAYER_NOT_IN_TEAM"


@pytest.mark.parametrize("goalkeepers", [0, 2], ids=["нет вратаря", "два вратаря"])
async def test_set_lineup_requires_exactly_one_goalkeeper(
    session: AsyncSession, goalkeepers: int
) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)
    first, second = await add_members(session, home, season, 2)

    with pytest.raises(AppError) as exc:
        await set_lineup(
            session,
            match.id,
            home.id,
            [(first.id, 1, goalkeepers >= 1), (second.id, 2, goalkeepers >= 2)],
        )
    assert exc.value.code == "GOALKEEPER_REQUIRED"


async def test_set_lineup_rejects_duplicate_players(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)
    gk = (await add_members(session, home, season, 1))[0]

    with pytest.raises(AppError) as exc:
        await set_lineup(session, match.id, home.id, [(gk.id, 1, True), (gk.id, 2, False)])
    assert exc.value.code == "DUPLICATE_PLAYERS"



async def test_set_lineup_rejects_closed_protocol(session: AsyncSession) -> None:
    match, home, away, season, tournament = await make_match_with_teams(session)
    closed = await make_match(session, tournament, home, away, round=2, home_score=1, away_score=0)
    assert closed.protocol_status == ProtocolStatus.CLOSED

    with pytest.raises(AppError) as exc:
        await set_lineup(session, closed.id, home.id, [(1, 1, True)])
    assert exc.value.code == "PROTOCOL_CLOSED"


async def test_set_lineup_rejects_cancelled_match(session: AsyncSession) -> None:
    season = await make_season(session, year=2026, start_date=SEASON_START, end_date=SEASON_END)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, teams=[home, away])
    match = await make_match(session, league, home, away, status=MatchStatus.CANCELLED)

    with pytest.raises(AppError) as exc:
        await set_lineup(session, match.id, home.id, [(1, 1, True)])
    assert exc.value.code == "MATCH_CANCELLED"


async def test_set_lineup_rejects_team_not_in_match(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)
    other = await make_team(session)

    with pytest.raises(AppError) as exc:
        await set_lineup(session, match.id, other.id, [(1, 1, True)])
    assert exc.value.code == "TEAM_NOT_IN_MATCH"


async def test_set_lineup_unknown_match(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await set_lineup(session, -1, 1, [(1, 1, True)])


async def test_captain_can_change_own_lineup_before_match(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session, scheduled_at=FUTURE)
    gk, other = await add_members(session, home, season, 2)

    lineup = await set_lineup(
        session,
        match.id,
        home.id,
        [(gk.id, 1, True), (other.id, 2, False)],
        captain_team_id=home.id,
    )
    assert len(lineup) == 2


async def test_captain_can_change_own_lineup_after_match_start(session: AsyncSession) -> None:
    """Пока протокол открыт, состав меняется в любое время, даже после начала матча (ТЗ, 14 п. 8)."""
    match, home, away, season, _ = await make_match_with_teams(
        session, scheduled_at=PAST_IN_SEASON
    )
    gk, other = await add_members(session, home, season, 2)

    lineup = await set_lineup(
        session,
        match.id,
        home.id,
        [(gk.id, 1, True), (other.id, 2, False)],
        captain_team_id=home.id,
    )
    assert len(lineup) == 2


async def test_captain_rejected_after_protocol_closed(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(
        session, scheduled_at=PAST_IN_SEASON
    )
    gk = (await add_members(session, home, season, 1))[0]
    await set_lineup(session, match.id, home.id, [(gk.id, 1, True)], captain_team_id=home.id)
    match.protocol_status = ProtocolStatus.CLOSED
    await session.flush()

    with pytest.raises(AppError) as exc:
        await set_lineup(session, match.id, home.id, [(gk.id, 1, True)], captain_team_id=home.id)
    assert exc.value.code == "PROTOCOL_CLOSED"


async def test_captain_cannot_change_foreign_lineup(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)

    with pytest.raises(PermissionDeniedError):
        await set_lineup(session, match.id, home.id, [(1, 1, True)], captain_team_id=away.id)


async def test_set_lineup_is_audited(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)
    gk = (await add_members(session, home, season, 1))[0]
    admin = await make_user(session)

    await set_lineup(session, match.id, home.id, [(gk.id, 1, True)], actor_id=admin.id)

    log = await session.scalar(select(AuditLog).where(AuditLog.action == "protocol.set_lineup"))
    assert log is not None and log.entity_id == match.id and log.user_id == admin.id



# --- 2.6 События, счёт, MVP, пенальти, технический результат ----------------------------------


async def test_set_events_derives_team_and_replaces(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)
    home_players, away_players = await with_lineups(session, match, home, away, season)
    scorer, assistant = home_players

    events = await set_events(
        session,
        match.id,
        [EventInput(EventType.GOAL, scorer.id, assist_player_id=assistant.id, minute=10)],
    )
    assert events[0].team_id == home.id

    # повторный вызов заменяет события целиком
    await set_events(session, match.id, [EventInput(EventType.OWN_GOAL, scorer.id, minute=20)])
    stored = list(
        await session.scalars(select(MatchEvent).where(MatchEvent.match_id == match.id))
    )
    assert len(stored) == 1
    assert stored[0].type == EventType.OWN_GOAL and stored[0].team_id == home.id


async def test_set_events_player_not_in_lineup(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)
    await with_lineups(session, match, home, away, season)
    free = await make_player(session)

    with pytest.raises(AppError) as exc:
        await set_events(session, match.id, [EventInput(EventType.GOAL, free.id)])
    assert exc.value.code == "PLAYER_NOT_IN_LINEUP"


async def test_set_events_assist_only_for_goals(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)
    home_players, _ = await with_lineups(session, match, home, away, season)

    with pytest.raises(AppError) as exc:
        await set_events(
            session,
            match.id,
            [EventInput(EventType.YELLOW, home_players[1].id, assist_player_id=home_players[0].id)],
        )
    assert exc.value.code == "ASSIST_NOT_ALLOWED"


async def test_set_events_assist_must_be_same_team(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)
    home_players, away_players = await with_lineups(session, match, home, away, season)

    with pytest.raises(AppError) as exc:
        await set_events(
            session,
            match.id,
            [EventInput(EventType.GOAL, home_players[1].id, assist_player_id=away_players[1].id)],
        )
    assert exc.value.code == "ASSIST_NOT_IN_TEAM"


async def test_set_events_assist_not_scorer(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)
    home_players, _ = await with_lineups(session, match, home, away, season)
    scorer = home_players[1]

    with pytest.raises(AppError) as exc:
        await set_events(
            session, match.id, [EventInput(EventType.GOAL, scorer.id, assist_player_id=scorer.id)]
        )
    assert exc.value.code == "VALIDATION_ERROR"


async def test_set_events_minute_range(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)
    home_players, _ = await with_lineups(session, match, home, away, season)

    with pytest.raises(AppError) as exc:
        await set_events(session, match.id, [EventInput(EventType.GOAL, home_players[1].id, minute=0)])
    assert exc.value.code == "VALIDATION_ERROR"


async def test_set_events_closed_protocol(session: AsyncSession) -> None:
    match, home, away, season, tournament = await make_match_with_teams(session)
    closed = await make_match(session, tournament, home, away, round=2, home_score=1, away_score=0)

    with pytest.raises(AppError) as exc:
        await set_events(session, closed.id, [EventInput(EventType.GOAL, 1)])
    assert exc.value.code == "PROTOCOL_CLOSED"


async def test_set_events_is_audited(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)
    home_players, _ = await with_lineups(session, match, home, away, season)
    admin = await make_user(session)

    await set_events(
        session, match.id, [EventInput(EventType.GOAL, home_players[1].id)], actor_id=admin.id
    )

    log = await session.scalar(select(AuditLog).where(AuditLog.action == "protocol.set_events"))
    assert log is not None and log.entity_id == match.id



async def test_set_result_stores_values(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)

    updated = await set_result(
        session, match.id, home_score=2, away_score=1, home_penalties=4, away_penalties=3
    )

    assert (updated.home_score, updated.away_score) == (2, 1)
    assert (updated.home_penalties, updated.away_penalties) == (4, 3)


async def test_set_result_rejects_negative_scores(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)

    with pytest.raises(AppError) as exc:
        await set_result(session, match.id, home_score=-1, away_score=0)
    assert exc.value.code == "VALIDATION_ERROR"


async def test_set_result_clears_technical_result(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)
    await set_technical_result(session, match.id, TechnicalResult.HOME_WIN)

    updated = await set_result(session, match.id, home_score=3, away_score=0)

    assert updated.technical_result is None
    assert (updated.home_score, updated.away_score) == (3, 0)


async def test_set_technical_result_home_win(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)

    updated = await set_technical_result(session, match.id, TechnicalResult.HOME_WIN)

    assert updated.technical_result == TechnicalResult.HOME_WIN
    assert (updated.home_score, updated.away_score) == (5, 0)


async def test_set_technical_result_away_win(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)

    updated = await set_technical_result(session, match.id, TechnicalResult.AWAY_WIN)

    assert (updated.home_score, updated.away_score) == (0, 5)


async def test_set_technical_result_both_lose(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)

    updated = await set_technical_result(session, match.id, TechnicalResult.BOTH_LOSE)

    assert updated.technical_result == TechnicalResult.BOTH_LOSE
    # «0 забитых, 5 пропущенных» каждой команде поле счёта не выражает
    assert (updated.home_score, updated.away_score) == (None, None)


async def test_set_technical_result_clears_penalties(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)
    await set_result(session, match.id, home_score=1, away_score=1, home_penalties=4, away_penalties=3)

    updated = await set_technical_result(session, match.id, TechnicalResult.HOME_WIN)

    assert (updated.home_penalties, updated.away_penalties) == (None, None)


async def test_set_technical_result_none_clears(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)
    await set_technical_result(session, match.id, TechnicalResult.HOME_WIN)

    updated = await set_technical_result(session, match.id, None)

    assert updated.technical_result is None
    assert (updated.home_score, updated.away_score) == (None, None)


async def test_set_technical_result_rejects_junk(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)

    with pytest.raises(AppError) as exc:
        await set_technical_result(session, match.id, "не-результат")
    assert exc.value.code == "VALIDATION_ERROR"



# --- 2.7 Закрытие, повторное открытие и судьи -------------------------------------------------


async def test_close_protocol_finishes_match(session: AsyncSession) -> None:
    match, home, away, tournament, home_players, away_players = await set_up_playable(session)
    await set_events(
        session,
        match.id,
        [
            EventInput(EventType.GOAL, home_players[1].id, minute=5),
            EventInput(EventType.PENALTY_GOAL, home_players[1].id, minute=15),
            EventInput(EventType.GOAL, away_players[1].id, minute=20),
        ],
    )
    await set_result(session, match.id, home_score=2, away_score=1)

    closed = await close_protocol(session, match.id, actor_id=(await make_user(session)).id)

    assert closed.status == MatchStatus.FINISHED
    assert closed.protocol_status == ProtocolStatus.CLOSED


async def test_close_protocol_score_mismatch(session: AsyncSession) -> None:
    match, home, away, tournament, home_players, away_players = await set_up_playable(session)
    await set_events(
        session,
        match.id,
        [
            EventInput(EventType.GOAL, home_players[1].id),
            EventInput(EventType.GOAL, away_players[1].id),
        ],
    )
    await set_result(session, match.id, home_score=2, away_score=0)

    with pytest.raises(AppError) as exc:
        await close_protocol(session, match.id)
    assert exc.value.code == "SCORE_MISMATCH"


async def test_close_protocol_own_goal_counts_for_opponent(session: AsyncSession) -> None:
    match, home, away, tournament, home_players, away_players = await set_up_playable(session)
    # гол хозяев + автогол хозяев: у гостей тоже один мяч -> 1:1
    await set_events(
        session,
        match.id,
        [
            EventInput(EventType.GOAL, home_players[1].id),
            EventInput(EventType.OWN_GOAL, home_players[1].id),
        ],
    )
    await set_result(session, match.id, home_score=1, away_score=1)

    closed = await close_protocol(session, match.id)

    assert closed.status == MatchStatus.FINISHED


async def test_close_protocol_requires_goalkeepers(session: AsyncSession) -> None:
    match, home, away, season, tournament = await make_match_with_teams(session)
    await set_result(session, match.id, home_score=0, away_score=0)

    with pytest.raises(AppError) as exc:
        await close_protocol(session, match.id)
    assert exc.value.code == "GOALKEEPER_REQUIRED"


async def test_close_protocol_mvp_must_be_in_lineup(session: AsyncSession) -> None:
    match, home, away, tournament, home_players, away_players = await set_up_playable(session)
    free = await make_player(session)
    await set_result(session, match.id, home_score=0, away_score=0, mvp_player_id=free.id)

    with pytest.raises(AppError) as exc:
        await close_protocol(session, match.id)
    assert exc.value.code == "MVP_NOT_IN_LINEUP"


async def test_close_protocol_league_rejects_penalties(session: AsyncSession) -> None:
    match, home, away, tournament, home_players, away_players = await set_up_playable(session)
    await set_events(
        session,
        match.id,
        [
            EventInput(EventType.GOAL, home_players[1].id),
            EventInput(EventType.GOAL, away_players[1].id),
        ],
    )
    await set_result(session, match.id, home_score=1, away_score=1, home_penalties=4, away_penalties=3)

    with pytest.raises(AppError) as exc:
        await close_protocol(session, match.id)
    assert exc.value.code == "PENALTIES_NOT_ALLOWED"


async def test_close_protocol_cup_draw_requires_penalties(session: AsyncSession) -> None:
    match, home, away, tournament, home_players, away_players = await set_up_playable(
        session, tournament_type=TournamentType.CUP
    )
    await set_events(
        session,
        match.id,
        [
            EventInput(EventType.GOAL, home_players[1].id),
            EventInput(EventType.GOAL, away_players[1].id),
        ],
    )
    await set_result(session, match.id, home_score=1, away_score=1)

    with pytest.raises(AppError) as exc:
        await close_protocol(session, match.id)
    assert exc.value.code == "PENALTIES_REQUIRED"


async def test_close_protocol_cup_draw_penalties_must_not_tie(session: AsyncSession) -> None:
    match, home, away, tournament, home_players, away_players = await set_up_playable(
        session, tournament_type=TournamentType.CUP
    )
    await set_events(
        session,
        match.id,
        [
            EventInput(EventType.GOAL, home_players[1].id),
            EventInput(EventType.GOAL, away_players[1].id),
        ],
    )
    await set_result(session, match.id, home_score=1, away_score=1, home_penalties=3, away_penalties=3)

    with pytest.raises(AppError) as exc:
        await close_protocol(session, match.id)
    assert exc.value.code == "PENALTIES_REQUIRED"


async def test_close_protocol_cup_draw_with_penalties(session: AsyncSession) -> None:
    match, home, away, tournament, home_players, away_players = await set_up_playable(
        session, tournament_type=TournamentType.CUP
    )
    await set_events(
        session,
        match.id,
        [
            EventInput(EventType.GOAL, home_players[1].id),
            EventInput(EventType.GOAL, away_players[1].id),
        ],
    )
    await set_result(session, match.id, home_score=1, away_score=1, home_penalties=4, away_penalties=3)

    closed = await close_protocol(session, match.id)

    assert closed.status == MatchStatus.FINISHED



async def test_close_protocol_cup_win_needs_no_penalties(session: AsyncSession) -> None:
    match, home, away, tournament, home_players, away_players = await set_up_playable(
        session, tournament_type=TournamentType.CUP
    )
    await set_events(
        session,
        match.id,
        [
            EventInput(EventType.GOAL, home_players[1].id),
            EventInput(EventType.GOAL, home_players[1].id),
            EventInput(EventType.GOAL, away_players[1].id),
        ],
    )
    await set_result(session, match.id, home_score=2, away_score=1)

    closed = await close_protocol(session, match.id)

    assert closed.status == MatchStatus.FINISHED


async def test_close_protocol_cup_rejects_penalties_without_draw(session: AsyncSession) -> None:
    """В кубке серия пенальти допустима только при ничьей, иначе `PENALTIES_NOT_ALLOWED` (4.7)."""
    match, home, away, tournament, home_players, away_players = await set_up_playable(
        session, tournament_type=TournamentType.CUP
    )
    await set_events(
        session,
        match.id,
        [
            EventInput(EventType.GOAL, home_players[1].id),
            EventInput(EventType.GOAL, home_players[1].id),
            EventInput(EventType.GOAL, away_players[1].id),
        ],
    )
    await set_result(
        session, match.id, home_score=2, away_score=1, home_penalties=4, away_penalties=3
    )

    with pytest.raises(AppError) as exc:
        await close_protocol(session, match.id)
    assert exc.value.code == "PENALTIES_NOT_ALLOWED"


async def test_close_protocol_supercup_rejects_penalties_without_draw(
    session: AsyncSession,
) -> None:
    """В суперкубке при не-ничьём счёте серия пенальти тоже запрещена (4.7)."""
    match, home, away, tournament, home_players, away_players = await set_up_playable(
        session, tournament_type=TournamentType.SUPERCUP
    )
    await set_events(session, match.id, [EventInput(EventType.GOAL, away_players[1].id)])
    await set_result(
        session, match.id, home_score=0, away_score=1, home_penalties=5, away_penalties=4
    )

    with pytest.raises(AppError) as exc:
        await close_protocol(session, match.id)
    assert exc.value.code == "PENALTIES_NOT_ALLOWED"


async def test_close_protocol_technical_result_skips_checks(session: AsyncSession) -> None:
    match, home, away, season, tournament = await make_match_with_teams(session)
    await set_technical_result(session, match.id, TechnicalResult.HOME_WIN)

    closed = await close_protocol(session, match.id)

    assert closed.status == MatchStatus.FINISHED
    assert closed.protocol_status == ProtocolStatus.CLOSED


async def test_close_protocol_already_closed(session: AsyncSession) -> None:
    match, home, away, season, tournament = await make_match_with_teams(session)
    await set_technical_result(session, match.id, TechnicalResult.HOME_WIN)
    await close_protocol(session, match.id)

    with pytest.raises(AppError) as exc:
        await close_protocol(session, match.id)
    assert exc.value.code == "PROTOCOL_CLOSED"


async def test_close_protocol_cancelled_match(session: AsyncSession) -> None:
    season = await make_season(session, year=2026, start_date=SEASON_START, end_date=SEASON_END)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, teams=[home, away])
    match = await make_match(session, league, home, away, status=MatchStatus.CANCELLED)

    with pytest.raises(AppError) as exc:
        await close_protocol(session, match.id)
    assert exc.value.code == "MATCH_CANCELLED"


async def test_close_protocol_is_audited(session: AsyncSession) -> None:
    match, home, away, season, tournament = await make_match_with_teams(session)
    await set_technical_result(session, match.id, TechnicalResult.HOME_WIN)
    admin = await make_user(session)

    await close_protocol(session, match.id, actor_id=admin.id)

    log = await session.scalar(select(AuditLog).where(AuditLog.action == "protocol.close"))
    assert log is not None and log.entity_id == match.id and log.user_id == admin.id


async def test_reopen_protocol(session: AsyncSession) -> None:
    match, home, away, season, tournament = await make_match_with_teams(session)
    await set_technical_result(session, match.id, TechnicalResult.HOME_WIN)
    await close_protocol(session, match.id)
    admin = await make_user(session)

    reopened = await reopen_protocol(session, match.id, actor_id=admin.id)

    assert reopened.protocol_status == ProtocolStatus.OPEN
    assert reopened.status == MatchStatus.SCHEDULED
    log = await session.scalar(select(AuditLog).where(AuditLog.action == "protocol.reopen"))
    assert log is not None and log.entity_id == match.id


async def test_reopen_protocol_requires_closed(session: AsyncSession) -> None:
    match, home, away, season, tournament = await make_match_with_teams(session)

    with pytest.raises(AppError) as exc:
        await reopen_protocol(session, match.id)
    assert exc.value.code == "PROTOCOL_NOT_CLOSED"



# --- Судьи на матче ---------------------------------------------------------------------------


async def test_assign_and_ensure_referee(session: AsyncSession) -> None:
    match, home, away, season, tournament = await make_match_with_teams(session)
    referee = await make_user(session, role=UserRole.REFEREE)
    admin = await make_user(session)

    row = await assign_referee(session, match.id, referee.id, actor_id=admin.id)

    assert row.match_id == match.id and row.user_id == referee.id
    await ensure_referee_assigned(session, match.id, referee.id)  # не бросает
    log = await session.scalar(select(AuditLog).where(AuditLog.action == "protocol.assign_referee"))
    assert log is not None and log.entity_id == match.id


async def test_assign_referee_requires_referee_role(session: AsyncSession) -> None:
    match, home, away, season, tournament = await make_match_with_teams(session)
    admin = await make_user(session, role=UserRole.ADMIN)

    with pytest.raises(AppError) as exc:
        await assign_referee(session, match.id, admin.id)
    assert exc.value.code == "NOT_A_REFEREE"


async def test_assign_referee_unknown_user(session: AsyncSession) -> None:
    match, home, away, season, tournament = await make_match_with_teams(session)

    with pytest.raises(NotFoundError):
        await assign_referee(session, match.id, -1)


async def test_assign_referee_twice_conflicts(session: AsyncSession) -> None:
    match, home, away, season, tournament = await make_match_with_teams(session)
    referee = await make_user(session, role=UserRole.REFEREE)
    await assign_referee(session, match.id, referee.id)

    with pytest.raises(ConflictError) as exc:
        await assign_referee(session, match.id, referee.id)
    assert exc.value.code == "REFEREE_ALREADY_ASSIGNED"


async def test_unassign_referee(session: AsyncSession) -> None:
    match, home, away, season, tournament = await make_match_with_teams(session)
    referee = await make_user(session, role=UserRole.REFEREE)
    await assign_referee(session, match.id, referee.id)

    await unassign_referee(session, match.id, referee.id)

    assert await session.get(MatchReferee, (match.id, referee.id)) is None


async def test_unassign_referee_not_assigned(session: AsyncSession) -> None:
    match, home, away, season, tournament = await make_match_with_teams(session)

    with pytest.raises(NotFoundError) as exc:
        await unassign_referee(session, match.id, 1)
    assert exc.value.code == "REFEREE_NOT_ASSIGNED"


async def test_ensure_referee_assigned_fails_when_not_assigned(session: AsyncSession) -> None:
    match, home, away, season, tournament = await make_match_with_teams(session)

    with pytest.raises(PermissionDeniedError) as exc:
        await ensure_referee_assigned(session, match.id, 1)
    assert exc.value.code == "NOT_ASSIGNED_REFEREE"



# --- Граничные случаи -------------------------------------------------------------------------


async def test_set_lineup_uses_today_for_undated_match(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session, scheduled_at=None)
    gk = (await add_members(session, home, season, 1))[0]

    lineup = await set_lineup(session, match.id, home.id, [(gk.id, 1, True)])

    assert len(lineup) == 1


async def test_set_result_rejects_negative_penalties(session: AsyncSession) -> None:
    match, home, away, season, _ = await make_match_with_teams(session)

    with pytest.raises(AppError) as exc:
        await set_result(session, match.id, home_score=1, away_score=0, home_penalties=-1)
    assert exc.value.code == "VALIDATION_ERROR"


async def test_close_protocol_away_own_goal_counts_for_home(session: AsyncSession) -> None:
    match, home, away, tournament, home_players, away_players = await set_up_playable(session)
    # гол гостей + автогол гостей: у хозяев тоже один мяч -> 1:1
    await set_events(
        session,
        match.id,
        [
            EventInput(EventType.GOAL, away_players[1].id),
            EventInput(EventType.OWN_GOAL, away_players[1].id),
        ],
    )
    await set_result(session, match.id, home_score=1, away_score=1)

    closed = await close_protocol(session, match.id)

    assert closed.status == MatchStatus.FINISHED


async def test_close_protocol_requires_known_teams(session: AsyncSession) -> None:
    season = await make_season(session, year=2026, start_date=SEASON_START, end_date=SEASON_END)
    cup = await make_tournament(session, season, type=TournamentType.CUP)
    match = await make_match(session, cup, None, None)
    await set_result(session, match.id, home_score=0, away_score=0)

    with pytest.raises(AppError) as exc:
        await close_protocol(session, match.id)
    assert exc.value.code == "MATCH_TEAMS_UNKNOWN"


async def test_close_protocol_event_player_must_be_in_lineup(session: AsyncSession) -> None:
    """Игрок, которого убрали из состава после внесения события, мешает закрыть протокол."""
    match, home, away, tournament, home_players, away_players = await set_up_playable(session)
    await set_events(
        session,
        match.id,
        [EventInput(EventType.GOAL, home_players[1].id)],
    )
    # игрока убрали из состава: событие осталось, а игрока в составе больше нет
    await set_lineup(session, match.id, home.id, [(home_players[0].id, 1, True)])
    await set_result(session, match.id, home_score=1, away_score=0)

    with pytest.raises(AppError) as exc:
        await close_protocol(session, match.id)
    assert exc.value.code == "PLAYER_NOT_IN_LINEUP"


async def test_close_protocol_event_team_must_match_player_team(session: AsyncSession) -> None:
    """Команда события должна совпадать с командой игрока по составу."""
    match, home, away, tournament, home_players, away_players = await set_up_playable(session)
    # событие с командой гостей, но игроком хозяев: по счёту гол засчитан гостям (1:0),
    # и проверка команды события срабатывает раньше проверки счёта
    session.add(
        MatchEvent(
            match_id=match.id,
            team_id=away.id,
            type=EventType.GOAL,
            player_id=home_players[1].id,
        )
    )
    await session.flush()
    await set_result(session, match.id, home_score=0, away_score=1)

    with pytest.raises(AppError) as exc:
        await close_protocol(session, match.id)
    assert exc.value.code == "PLAYER_NOT_IN_LINEUP"


async def test_close_protocol_assist_must_be_in_lineup(session: AsyncSession) -> None:
    """Ассистент, которого убрали из состава, мешает закрыть протокол."""
    match, home, away, tournament, home_players, away_players = await set_up_playable(session)
    await set_events(
        session,
        match.id,
        [EventInput(EventType.GOAL, home_players[1].id, assist_player_id=home_players[0].id)],
    )
    # ассистента убрали из состава: событие осталось с ассистентом вне состава
    await set_lineup(session, match.id, home.id, [(home_players[1].id, 1, True)])
    await set_result(session, match.id, home_score=1, away_score=0)

    with pytest.raises(AppError) as exc:
        await close_protocol(session, match.id)
    assert exc.value.code == "ASSIST_NOT_IN_TEAM"

