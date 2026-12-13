"""Сквозной сценарий сезона (ТЗ, 3.3–3.7, задача 2.17).

Открыть сезон → расписание лиги → протоколы → завершение лиги → сетка кубка → кубок →
суперкубок → открыть следующий сезон и проверить перенос составов и места без игры.
"""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import Match, Tournament
from app.models.enums import EventType, MatchStatus, TournamentStatus
from app.services import bracket, protocol, queries, schedule, seasons, supercup, tournaments
from tests.factories import (
    make_division,
    make_membership,
    make_player,
    make_season,
    make_team,
)

LINEUP_SIZE = 8


def _moment(season, offset_days: int) -> datetime:
    return datetime.combine(
        season.start_date + timedelta(days=offset_days),
        time(12, 0),
        tzinfo=ZoneInfo(settings.timezone),
    )


async def _team_with_roster(session: AsyncSession, season, count: int = 9):
    team = await make_team(session)
    players = []
    for _ in range(count):
        player = await make_player(session)
        await make_membership(session, player, team, season, joined_on=season.start_date)
        players.append(player)
    return team, players


async def _play(session: AsyncSession, match: Match, home: list, away: list) -> None:
    """Детерминированный матч: победа хозяев 2:1, один вратарь в каждой команде."""
    home_lineup = [(p.id, i + 1, i == 0) for i, p in enumerate(home[:LINEUP_SIZE])]
    away_lineup = [(p.id, i + 1, i == 0) for i, p in enumerate(away[:LINEUP_SIZE])]
    await protocol.set_lineup(session, match.id, match.home_team_id, home_lineup)
    await protocol.set_lineup(session, match.id, match.away_team_id, away_lineup)
    await protocol.set_events(
        session,
        match.id,
        [
            protocol.EventInput(EventType.GOAL, home[1].id, home[2].id, 10),
            protocol.EventInput(EventType.GOAL, home[3].id, None, 20),
            protocol.EventInput(EventType.GOAL, away[1].id, None, 30),
        ],
    )
    await protocol.set_result(
        session, match.id, home_score=2, away_score=1, mvp_player_id=home[1].id
    )
    await protocol.close_protocol(session, match.id)


async def _play_full_cup(
    session: AsyncSession, cup: Tournament, rosters: dict, day: datetime
) -> None:
    max_round = await session.scalar(
        select(func.max(Match.round)).where(Match.tournament_id == cup.id)
    )
    for round_index in range(1, (max_round or 0) + 1):
        matches = list(
            await session.scalars(
                select(Match)
                .where(
                    Match.tournament_id == cup.id,
                    Match.round == round_index,
                    Match.status == MatchStatus.SCHEDULED,
                )
                .order_by(Match.bracket_slot)
            )
        )
        for match in matches:
            if match.home_team_id is None or match.away_team_id is None:
                continue
            await schedule.update_match(session, match.id, scheduled_at=day)
            await _play(session, match, rosters[match.home_team_id], rosters[match.away_team_id])


async def test_full_season_flow(session: AsyncSession) -> None:
    season1 = await make_season(
        session, year=2026, start_date=date(2026, 1, 1), end_date=date(2026, 12, 31)
    )
    await seasons.open_season(session, season1.id, actor_id=None)
    division = await make_division(session, level=1)

    rosters: dict[int, list] = {}
    teams = []
    for _ in range(6):
        team, players = await _team_with_roster(session, season1)
        teams.append(team)
        rosters[team.id] = players

    # Лига: расписание, все матчи, завершение и победитель
    league = await tournaments.create_league(
        session, season1.id, division_id=division.id, actor_id=None
    )
    for team in teams:
        await tournaments.add_tournament_team(session, league.id, team.id, actor_id=None)
    await schedule.generate_league_schedule(
        session, league.id, start_at=_moment(season1, 10), actor_id=None
    )
    league_matches = list(
        await session.scalars(
            select(Match).where(Match.tournament_id == league.id).order_by(Match.round, Match.id)
        )
    )
    assert len(league_matches) == 15  # 6 команд, один круг
    for match in league_matches:
        await _play(session, match, rosters[match.home_team_id], rosters[match.away_team_id])

    await session.refresh(league)
    assert league.status == TournamentStatus.FINISHED
    standings = await queries.get_standings(session, league.id)
    assert league.winner_team_id == standings[0].team_id

    # Кубок: сетка из 6 команд (8 мест, 2 без игры) и полное проигрывание
    cup = await tournaments.create_cup(session, season1.id, actor_id=None)
    for team in teams:
        await tournaments.add_tournament_team(session, cup.id, team.id, actor_id=None)
    plan = await bracket.generate_bracket(session, cup.id, actor_id=None)
    assert plan.size == 8 and len(plan.byes) == 2
    await _play_full_cup(session, cup, rosters, _moment(season1, 40))
    await session.refresh(cup)
    assert cup.status == TournamentStatus.FINISHED and cup.winner_team_id is not None

    # Суперкубок: участники из победителей лиги и кубка, матч играется
    supercup_match = await supercup.determine_supercup_participants(
        session, season1.id, actor_id=None
    )
    await schedule.update_match(
        session, supercup_match.id, scheduled_at=_moment(season1, 60), actor_id=None
    )
    await _play(
        session,
        supercup_match,
        rosters[supercup_match.home_team_id],
        rosters[supercup_match.away_team_id],
    )
    supercup_tournament = await session.get(Tournament, supercup_match.tournament_id)
    await session.refresh(supercup_tournament)
    assert supercup_tournament.status == TournamentStatus.FINISHED
    assert supercup_tournament.winner_team_id is not None

    # Открытие следующего сезона: составы переносятся
    season2 = await make_season(
        session, year=2027, start_date=date(2027, 1, 1), end_date=date(2027, 6, 30)
    )
    _, carried = await seasons.open_season(session, season2.id, actor_id=None)
    assert carried == sum(len(roster) for roster in rosters.values())

    squad = await queries.get_team_squad(session, teams[0].id, season2.id)
    assert {entry.player.id for entry in squad} == {player.id for player in rosters[teams[0].id]}

    # Кубок нового сезона: места без игры у победителей прошлого сезона
    cup2 = await tournaments.create_cup(session, season2.id, actor_id=None)
    for team in teams:
        await tournaments.add_tournament_team(session, cup2.id, team.id, actor_id=None)
    plan2 = await bracket.generate_bracket(session, cup2.id, actor_id=None)
    assert plan2.size == 8 and len(plan2.byes) == 2
    assert league.winner_team_id in plan2.byes
    assert cup.winner_team_id in plan2.byes
    assert plan2.seeds[league.winner_team_id] == 1
