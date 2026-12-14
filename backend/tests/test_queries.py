"""Выборки для публичных страниц (ТЗ, 3.3, 3.7, 5, 7, задача 2.13)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import MatchEvent, MatchLineup
from app.models.enums import EventType, LeftVia, MatchStatus, TournamentStatus, TournamentType
from app.services import queries
from tests.factories import (
    make_award_type,
    make_division,
    make_match,
    make_membership,
    make_player,
    make_player_award,
    make_season,
    make_team,
    make_tournament,
)

TZ = ZoneInfo(settings.timezone)


def at(day: int, hour: int = 12) -> datetime:
    return datetime(2026, 3, day, hour, tzinfo=TZ)


class World:
    """Лига из трёх команд и четырёх матчей: два сыграны, один назначен, один перенесён."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def build(self) -> "World":
        s = self.session
        self.season = await make_season(s, is_current=True)
        self.division = await make_division(s, level=1)
        self.a, self.b, self.c = [await make_team(s) for _ in range(3)]
        self.league = await make_tournament(
            s, self.season, division=self.division, teams=[self.a, self.b, self.c]
        )
        self.m1 = await make_match(
            s, self.league, self.a, self.b, round=1, home_score=2, away_score=1, scheduled_at=at(1)
        )
        self.m2 = await make_match(
            s, self.league, self.a, self.c, round=2, status=MatchStatus.SCHEDULED, scheduled_at=at(8, 14)
        )
        self.m3 = await make_match(
            s, self.league, self.b, self.c, round=2, home_score=0, away_score=0, scheduled_at=at(8, 16)
        )
        self.m4 = await make_match(
            s, self.league, self.a, self.b, round=3, status=MatchStatus.POSTPONED, scheduled_at=at(15)
        )
        return self


@pytest.fixture
async def world(session: AsyncSession) -> World:
    return await World(session).build()


async def test_list_matches_by_tournament_sorted_by_date(session: AsyncSession, world: World) -> None:
    items, total = await queries.list_matches(session, tournament_id=world.league.id)
    assert total == 4
    assert [m.id for m in items] == [world.m1.id, world.m2.id, world.m3.id, world.m4.id]


async def test_list_matches_by_team(session: AsyncSession, world: World) -> None:
    items, total = await queries.list_matches(
        session, tournament_id=world.league.id, team_id=world.a.id
    )
    assert total == 3
    assert {m.id for m in items} == {world.m1.id, world.m2.id, world.m4.id}


async def test_list_matches_by_round_and_status(session: AsyncSession, world: World) -> None:
    items, total = await queries.list_matches(
        session, tournament_id=world.league.id, round_number=2
    )
    assert total == 2 and {m.id for m in items} == {world.m2.id, world.m3.id}

    items, total = await queries.list_matches(
        session, tournament_id=world.league.id, status=MatchStatus.FINISHED
    )
    assert total == 2 and {m.id for m in items} == {world.m1.id, world.m3.id}


async def test_list_matches_date_filter(session: AsyncSession, world: World) -> None:
    items, total = await queries.list_matches(
        session, tournament_id=world.league.id, date_from=date(2026, 3, 8), date_to=date(2026, 3, 8)
    )
    assert total == 2 and {m.id for m in items} == {world.m2.id, world.m3.id}

    items, total = await queries.list_matches(
        session, tournament_id=world.league.id, date_from=date(2026, 3, 10)
    )
    assert total == 1 and items[0].id == world.m4.id


async def test_list_matches_pagination(session: AsyncSession, world: World) -> None:
    items, total = await queries.list_matches(
        session, tournament_id=world.league.id, limit=2, offset=0
    )
    assert total == 4 and [m.id for m in items] == [world.m1.id, world.m2.id]

    items, total = await queries.list_matches(
        session, tournament_id=world.league.id, limit=2, offset=2
    )
    assert total == 4 and [m.id for m in items] == [world.m3.id, world.m4.id]


async def test_list_matches_by_season(session: AsyncSession, world: World) -> None:
    other_season = await make_season(session)
    t1, t2 = await make_team(session), await make_team(session)
    other_league = await make_tournament(session, other_season, teams=[t1, t2])
    other_match = await make_match(
        session, other_league, t1, t2, home_score=1, away_score=0, scheduled_at=at(2)
    )

    items, total = await queries.list_matches(session, season_id=world.season.id)
    assert total == 4
    assert other_match.id not in {m.id for m in items}

    items, total = await queries.list_matches(session, season_id=other_season.id)
    assert total == 1 and items[0].id == other_match.id


async def test_team_recent_and_upcoming_matches(session: AsyncSession, world: World) -> None:
    recent = await queries.get_team_recent_matches(session, world.a.id)
    assert [m.id for m in recent] == [world.m1.id]

    upcoming = await queries.get_team_upcoming_matches(session, world.a.id, now=at(1))
    assert [m.id for m in upcoming] == [world.m2.id, world.m4.id]


async def test_player_recent_matches(session: AsyncSession, world: World) -> None:
    player = await make_player(session)
    session.add(MatchLineup(match_id=world.m1.id, player_id=player.id, team_id=world.a.id))
    session.add(MatchLineup(match_id=world.m3.id, player_id=player.id, team_id=world.b.id))
    await session.flush()

    items = await queries.get_player_recent_matches(session, player.id)
    assert [m.id for m in items] == [world.m3.id, world.m1.id]


async def test_team_squad_current_and_past_season(session: AsyncSession) -> None:
    current = await make_season(
        session, start_date=date(2026, 2, 1), end_date=date(2026, 6, 30), is_current=True
    )
    past = await make_season(session, start_date=date(2025, 9, 1), end_date=date(2025, 12, 30))
    team = await make_team(session)
    p1, p2, p3 = [await make_player(session) for _ in range(3)]
    await make_membership(session, p1, team, current, joined_on=date(2026, 2, 1))
    await make_membership(session, p2, team, current, joined_on=date(2026, 2, 1))
    await make_membership(
        session, p3, team, current, joined_on=date(2026, 2, 1), left_on=date(2026, 3, 1),
        left_via=LeftVia.RELEASE,
    )  # fmt: skip
    await make_membership(
        session, p1, team, past, joined_on=date(2025, 9, 1), left_on=date(2025, 12, 30),
        left_via=LeftVia.SEASON_END,
    )  # fmt: skip

    current_squad = await queries.get_team_squad(session, team.id, current.id)
    assert {entry.player.id for entry in current_squad} == {p1.id, p2.id}
    past_squad = await queries.get_team_squad(session, team.id, past.id)
    assert {entry.player.id for entry in past_squad} == {p1.id}


async def test_team_current_division(session: AsyncSession, world: World) -> None:
    division = await queries.get_team_current_division(session, world.a.id)
    assert division is not None and division.id == world.division.id

    unknown = await make_team(session)
    assert await queries.get_team_current_division(session, unknown.id) is None


async def test_player_current_team_and_free_agent(session: AsyncSession, world: World) -> None:
    player = await make_player(session)
    free = await make_player(session)
    await make_membership(session, player, world.a, world.season, joined_on=world.season.start_date)

    team = await queries.get_player_current_team(session, player.id)
    assert team is not None and team.id == world.a.id
    assert await queries.get_player_current_team(session, free.id) is None


async def test_player_captain_of(session: AsyncSession, world: World) -> None:
    captain = await make_player(session)
    world.a.captain_player_id = captain.id
    await session.flush()

    team = await queries.get_player_captain_of(session, captain.id)
    assert team is not None and team.id == world.a.id
    assert await queries.get_player_captain_of(session, (await make_player(session)).id) is None



async def test_team_tournament_stats(session: AsyncSession, world: World) -> None:
    goalkeeper, scorer, assistant, away_player = [await make_player(session) for _ in range(4)]
    match = world.m1
    session.add_all(
        [
            MatchLineup(match_id=match.id, player_id=goalkeeper.id, team_id=world.a.id, is_goalkeeper=True),
            MatchLineup(match_id=match.id, player_id=scorer.id, team_id=world.a.id),
            MatchLineup(match_id=match.id, player_id=assistant.id, team_id=world.a.id),
            MatchLineup(match_id=match.id, player_id=away_player.id, team_id=world.b.id),
            MatchEvent(match_id=match.id, team_id=world.a.id, type=EventType.GOAL, player_id=scorer.id, assist_player_id=assistant.id),
            MatchEvent(match_id=match.id, team_id=world.a.id, type=EventType.PENALTY_GOAL, player_id=scorer.id),
            MatchEvent(match_id=match.id, team_id=world.b.id, type=EventType.GOAL, player_id=away_player.id),
        ]
    )
    await session.flush()

    stats = await queries.get_team_tournament_stats(session, world.a.id, world.league.id)
    assert stats.standing is not None
    assert (stats.standing.team_id, stats.standing.points) == (world.a.id, 3)
    assert stats.top_scorers[0].player.id == scorer.id
    assert stats.top_scorers[0].stats.goals == 2
    assert stats.top_assists[0].player.id == assistant.id
    assert stats.top_assists[0].stats.assists == 1
    # игрок чужой команды в лидеры команды не попадает
    assert all(line.player.id != away_player.id for line in stats.top_scorers)


async def test_team_tournament_stats_without_standing(session: AsyncSession, world: World) -> None:
    cup = await make_tournament(
        session, world.season, type=TournamentType.CUP, teams=[world.a, world.b]
    )
    stats = await queries.get_team_tournament_stats(session, world.a.id, cup.id)
    assert stats.standing is None
    assert stats.top_scorers == [] and stats.top_assists == []


async def test_list_free_agents(session: AsyncSession, world: World) -> None:
    free = await make_player(session, last_name="Свободный")
    occupied = await make_player(session, last_name="Занятый")
    await make_membership(
        session, occupied, world.a, world.season, joined_on=world.season.start_date
    )

    items, total = await queries.list_free_agents(session)
    assert total == 1
    assert [p.id for p in items] == [free.id]


async def test_list_seasons_newest_first_with_pagination(session: AsyncSession) -> None:
    s1 = await make_season(
        session, year=2024, start_date=date(2024, 2, 1), end_date=date(2024, 6, 30)
    )
    s2 = await make_season(
        session, year=2025, start_date=date(2025, 2, 1), end_date=date(2025, 6, 30)
    )
    s3 = await make_season(
        session, year=2026, start_date=date(2026, 2, 1), end_date=date(2026, 6, 30)
    )

    items, total = await queries.list_seasons(session)
    assert total == 3
    assert [season.id for season in items] == [s3.id, s2.id, s1.id]

    items, total = await queries.list_seasons(session, limit=2, offset=1)
    assert total == 3
    assert [season.id for season in items] == [s2.id, s1.id]


async def test_get_season_tournaments_with_division_and_winner(session: AsyncSession) -> None:
    season = await make_season(session, year=2026)
    division = await make_division(session, level=1)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, division=division, teams=[home, away])
    league.winner_team_id = home.id
    cup = await make_tournament(session, season, type=TournamentType.CUP, teams=[home, away])
    await session.flush()

    rows = await queries.get_season_tournaments(session, season.id)
    assert [row.tournament.id for row in rows] == [league.id, cup.id]
    assert rows[0].division is not None and rows[0].division.id == division.id
    assert rows[0].winner is not None and rows[0].winner.id == home.id
    assert rows[1].division is None and rows[1].winner is None


async def test_get_season_awards_overview_merges_auto_and_manual(
    session: AsyncSession,
) -> None:
    season = await make_season(session, year=2026)
    division = await make_division(session, level=1)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, division=division, teams=[home, away])
    league.status = TournamentStatus.FINISHED

    scorer = await make_player(session)
    match = await make_match(session, league, home, away, home_score=1, away_score=0)
    session.add(MatchLineup(match_id=match.id, player_id=scorer.id, team_id=home.id))
    session.add(
        MatchEvent(match_id=match.id, team_id=home.id, type=EventType.GOAL, player_id=scorer.id)
    )
    await session.flush()

    award_type = await make_award_type(session, name="MVP сезона")
    manual_player = await make_player(session)
    await make_player_award(
        session, award_type, season, manual_player, tournament=league, team=home
    )

    items = await queries.get_season_awards_overview(session, season.id)
    assert {item.source for item in items} == {
        queries.AwardSource.AUTO,
        queries.AwardSource.MANUAL,
    }
    manual = [item for item in items if item.source == queries.AwardSource.MANUAL]
    assert manual[0].award_type == "MVP сезона"
    assert manual[0].player.id == manual_player.id
    assert manual[0].team is not None and manual[0].team.id == home.id
    assert manual[0].tournament is not None and manual[0].tournament.id == league.id
    auto = [item for item in items if item.source == queries.AwardSource.AUTO]
    assert all(item.tournament is not None and item.tournament.id == league.id for item in auto)
    # Автоматические награды идут раньше ручных в рамках одного турнира
    assert items[-1].source == queries.AwardSource.MANUAL


