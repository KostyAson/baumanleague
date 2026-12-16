"""Автоматические личные награды «на лету» (ТЗ, раздел 7)."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.models import MatchEvent, MatchLineup
from app.models.enums import EventType, MatchStatus, TechnicalResult, TournamentStatus, TournamentType
from app.services import awards
from tests.factories import (
    make_division,
    make_match,
    make_player,
    make_season,
    make_team,
    make_tournament,
)


async def _lineup(session, match, team, players) -> None:
    for player in players:
        session.add(
            MatchLineup(match_id=match.id, player_id=player.id, team_id=team.id, is_goalkeeper=False)
        )
    await session.flush()


async def _goal(session, match, team, scorer, assist=None) -> None:
    session.add(
        MatchEvent(
            match_id=match.id,
            team_id=team.id,
            type=EventType.GOAL,
            player_id=scorer.id,
            assist_player_id=assist.id if assist else None,
        )
    )
    await session.flush()


async def _finished_league(session, *, teams):
    season = await make_season(session)
    division = await make_division(session, level=1)
    league = await make_tournament(session, season, division=division, teams=teams)
    league.status = TournamentStatus.FINISHED
    await session.flush()
    return season, league


def _by_category(result):
    return {award.category: award for award in result}


async def test_league_awards_by_category(session: AsyncSession) -> None:
    home = await make_team(session)
    away = await make_team(session)
    _, league = await _finished_league(session, teams=[home, away])
    h1, h2, h3 = [await make_player(session) for _ in range(3)]
    a1, a2 = [await make_player(session) for _ in range(2)]

    m1 = await make_match(session, league, home, away, round=1, home_score=3, away_score=0)
    await _lineup(session, m1, home, [h1, h2, h3])
    await _lineup(session, m1, away, [a1, a2])
    await _goal(session, m1, home, h1, assist=h2)
    await _goal(session, m1, home, h1, assist=h2)
    await _goal(session, m1, home, h3)

    m2 = await make_match(session, league, home, away, round=2, home_score=1, away_score=1)
    await _lineup(session, m2, home, [h1, h3])
    await _lineup(session, m2, away, [a1, a2])
    await _goal(session, m2, home, h1)
    await _goal(session, m2, away, a1)

    result = _by_category(await awards.get_tournament_awards(session, league.id))
    goals = result[awards.AwardCategory.GOALS]
    assert goals.player_id == h1.id
    assert (goals.value, goals.games) == (3, 2)
    assert goals.tournament_type == TournamentType.LEAGUE
    assert goals.team_id == home.id
    assists = result[awards.AwardCategory.ASSISTS]
    assert assists.player_id == h2.id
    assert (assists.value, assists.games) == (2, 1)
    contributions = result[awards.AwardCategory.GOAL_CONTRIBUTIONS]
    assert (contributions.player_id, contributions.value) == (h1.id, 3)


async def test_award_tie_break_by_fewer_games(session: AsyncSession) -> None:
    home = await make_team(session)
    away = await make_team(session)
    _, league = await _finished_league(session, teams=[home, away])
    h1, h2 = await make_player(session), await make_player(session)
    a1 = await make_player(session)

    m1 = await make_match(session, league, home, away, round=1, home_score=2, away_score=0)
    await _lineup(session, m1, home, [h1, h2])
    await _lineup(session, m1, away, [a1])
    await _goal(session, m1, home, h1)
    await _goal(session, m1, home, h1)

    m2 = await make_match(session, league, home, away, round=2, home_score=2, away_score=0)
    await _lineup(session, m2, home, [h2])
    await _lineup(session, m2, away, [a1])
    await _goal(session, m2, home, h2)
    await _goal(session, m2, home, h2)

    result = _by_category(await awards.get_tournament_awards(session, league.id))
    goals = result[awards.AwardCategory.GOALS]
    # У h1 и h2 по 2 гола, но h1 сыграл меньше матчей — он лучший
    assert (goals.player_id, goals.value, goals.games) == (h1.id, 2, 1)
    assert awards.AwardCategory.ASSISTS not in result


async def test_no_awards_without_positive_stats(session: AsyncSession) -> None:
    home = await make_team(session)
    away = await make_team(session)
    season, league = await _finished_league(session, teams=[home, away])
    player = await make_player(session)
    match = await make_match(session, league, home, away, home_score=0, away_score=0)
    await _lineup(session, match, home, [player])

    assert await awards.get_tournament_awards(session, league.id) == []
    assert await awards.get_season_awards(session, season.id) == []


async def test_awards_only_for_finished_tournaments(session: AsyncSession) -> None:
    season = await make_season(session)
    division = await make_division(session, level=1)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, division=division, teams=[home, away])
    scorer = await make_player(session)
    match = await make_match(session, league, home, away, home_score=1, away_score=0)
    await _lineup(session, match, home, [scorer])
    await _goal(session, match, home, scorer)
    await session.flush()

    # Турнир ещё не завершён (status = planned): награды не выдаются
    assert await awards.get_tournament_awards(session, league.id) == []
    assert await awards.get_season_awards(session, season.id) == []


async def test_cup_and_season_awards(session: AsyncSession) -> None:
    season = await make_season(session)
    division = await make_division(session, level=1)
    league_home, league_away = await make_team(session), await make_team(session)
    league = await make_tournament(
        session, season, division=division, teams=[league_home, league_away]
    )
    league.status = TournamentStatus.FINISHED
    cup_home, cup_away = await make_team(session), await make_team(session)
    cup = await make_tournament(
        session, season, type=TournamentType.CUP, teams=[cup_home, cup_away]
    )
    cup.status = TournamentStatus.FINISHED
    cup.winner_team_id = cup_home.id

    league_scorer = await make_player(session)
    league_match = await make_match(
        session, league, league_home, league_away, home_score=2, away_score=0
    )
    await _lineup(session, league_match, league_home, [league_scorer])
    await _goal(session, league_match, league_home, league_scorer)
    await _goal(session, league_match, league_home, league_scorer)

    cup_scorer = await make_player(session)
    final = await make_match(session, cup, cup_home, cup_away, home_score=1, away_score=0)
    await _lineup(session, final, cup_home, [cup_scorer])
    await _goal(session, final, cup_home, cup_scorer)

    season_awards = await awards.get_season_awards(session, season.id)
    by_tournament: dict[int, list] = {}
    for award in season_awards:
        by_tournament.setdefault(award.tournament_id, []).append(award)
    assert set(by_tournament) == {league.id, cup.id}

    cup_goals = _by_category(by_tournament[cup.id])[awards.AwardCategory.GOALS]
    assert cup_goals.player_id == cup_scorer.id
    assert cup_goals.tournament_type == TournamentType.CUP
    assert cup_goals.season_id == season.id

    league_goals = _by_category(by_tournament[league.id])[awards.AwardCategory.GOALS]
    assert league_goals.player_id == league_scorer.id


async def test_award_team_ignores_cancelled_and_technical_matches(session: AsyncSession) -> None:
    """Команда награды считается только по сыгранным матчам (finished без технического)."""
    home = await make_team(session)
    away = await make_team(session)
    _, league = await _finished_league(session, teams=[home, away])
    scorer = await make_player(session)
    player_team = await make_team(session)

    played = await make_match(session, league, home, away, round=1, home_score=2, away_score=0)
    await _lineup(session, played, home, [scorer])
    await _goal(session, played, home, scorer)
    await _goal(session, played, home, scorer)
    # отменённый матч в чужой команде и технический матч в чужой команде не должны влиять
    cancelled = await make_match(
        session, league, home, player_team, round=2, status=MatchStatus.CANCELLED
    )
    await _lineup(session, cancelled, player_team, [scorer])
    technical = await make_match(
        session, league, home, player_team, round=3, home_score=5, away_score=0,
        technical_result=TechnicalResult.HOME_WIN,
    )  # fmt: skip
    await _lineup(session, technical, player_team, [scorer])

    result = _by_category(await awards.get_tournament_awards(session, league.id))
    goals = result[awards.AwardCategory.GOALS]
    assert goals.player_id == scorer.id
    assert goals.team_id == home.id


async def test_player_awards_filter(session: AsyncSession) -> None:
    home = await make_team(session)
    away = await make_team(session)
    _, league = await _finished_league(session, teams=[home, away])
    scorer = await make_player(session)
    assister = await make_player(session)
    match = await make_match(session, league, home, away, home_score=1, away_score=0)
    await _lineup(session, match, home, [scorer, assister])
    await _goal(session, match, home, scorer, assist=assister)

    scorer_categories = {a.category for a in await awards.get_player_awards(session, scorer.id)}
    assert awards.AwardCategory.GOALS in scorer_categories
    assert awards.AwardCategory.ASSISTS not in scorer_categories

    assister_categories = {
        a.category for a in await awards.get_player_awards(session, assister.id)
    }
    assert assister_categories == {awards.AwardCategory.ASSISTS}


async def test_player_awards_skip_zero_and_absent_players(session: AsyncSession) -> None:
    """Игрок без результативных действий и игрок, не игравший в турнире, наград не получают."""
    home = await make_team(session)
    away = await make_team(session)
    _, league = await _finished_league(session, teams=[home, away])
    scorer = await make_player(session)
    bench = await make_player(session)  # выходил на поле, но без голов и передач
    stranger = await make_player(session)  # в турнире не играл
    match = await make_match(session, league, home, away, home_score=1, away_score=0)
    await _lineup(session, match, home, [scorer, bench])
    await _goal(session, match, home, scorer)

    assert await awards.get_player_awards(session, bench.id) == []
    assert await awards.get_player_awards(session, stranger.id) == []


async def test_supercup_has_no_awards(session: AsyncSession) -> None:
    season = await make_season(session)
    home, away = await make_team(session), await make_team(session)
    supercup = await make_tournament(
        session, season, type=TournamentType.SUPERCUP, teams=[home, away]
    )
    supercup.status = TournamentStatus.FINISHED
    supercup.winner_team_id = home.id
    scorer = await make_player(session)
    match = await make_match(session, supercup, home, away, home_score=1, away_score=0)
    await _lineup(session, match, home, [scorer])
    await _goal(session, match, home, scorer)
    await session.flush()

    assert await awards.get_tournament_awards(session, supercup.id) == []
    assert await awards.get_season_awards(session, season.id) == []


async def test_unknown_references(session: AsyncSession) -> None:
    with pytest.raises(NotFoundError):
        await awards.get_tournament_awards(session, 999_999)
    with pytest.raises(NotFoundError):
        await awards.get_season_awards(session, 999_999)
    with pytest.raises(NotFoundError):
        await awards.get_player_awards(session, 999_999)

