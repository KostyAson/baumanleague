"""Выборки для публичных страниц (ТЗ, 3.3, 3.7, 5, 7, задача 2.13)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import MatchEvent, MatchLineup, MatchReferee, TournamentTeam
from app.models.enums import (
    EventType,
    LeftVia,
    MatchStatus,
    ProtocolStatus,
    TournamentStatus,
    TournamentType,
    UserRole,
)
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
    make_user,
    make_venue,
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


async def test_player_matches(session: AsyncSession, world: World) -> None:
    player = await make_player(session)
    session.add(MatchLineup(match_id=world.m1.id, player_id=player.id, team_id=world.a.id))
    session.add(MatchLineup(match_id=world.m3.id, player_id=player.id, team_id=world.b.id))
    await session.flush()

    items, total = await queries.list_player_matches(session, player.id)
    assert [m.id for m in items] == [world.m3.id, world.m1.id]
    assert total == 2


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


async def test_list_players_free_agent_filter(session: AsyncSession, world: World) -> None:
    free = await make_player(session, last_name="Свободный")
    occupied = await make_player(session, last_name="Занятый")
    await make_membership(
        session, occupied, world.a, world.season, joined_on=world.season.start_date
    )

    items, total = await queries.list_players(session, free_agent=True)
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




# --- Турниры, матчи и команды (задачи 3.2–3.4) -----------------------------------------------


async def test_load_teams(session: AsyncSession) -> None:
    a, b = await make_team(session), await make_team(session)

    teams = await queries.load_teams(session, [a.id, b.id, None, a.id])
    assert set(teams) == {a.id, b.id}
    assert teams[a.id].name == a.name
    assert await queries.load_teams(session, []) == {}


async def test_list_teams_search_and_pagination(session: AsyncSession) -> None:
    await make_team(session, name="Альфа")
    await make_team(session, name="Бета")
    await make_team(session, name="Гамма")

    items, total = await queries.list_teams(session)
    assert total == 3
    assert [team.name for team in items] == ["Альфа", "Бета", "Гамма"]

    items, total = await queries.list_teams(session, search="бет")  # регистр не важен
    assert total == 1 and items[0].name == "Бета"

    items, total = await queries.list_teams(session, limit=1, offset=1)
    assert total == 3 and [team.name for team in items] == ["Бета"]


async def test_get_team_captain(session: AsyncSession) -> None:
    team = await make_team(session)
    captain = await make_player(session)
    team.captain_player_id = captain.id
    await session.flush()

    found = await queries.get_team_captain(session, team)
    assert found is not None and found.id == captain.id
    assert await queries.get_team_captain(session, await make_team(session)) is None


async def test_list_tournament_teams_by_seed(session: AsyncSession) -> None:
    season = await make_season(session)
    division = await make_division(session, level=1)
    first = await make_team(session, name="Первая")
    second = await make_team(session, name="Вторая")
    tournament = await make_tournament(session, season, division=division, teams=[first, second])
    rows = list(
        await session.scalars(
            select(TournamentTeam).where(TournamentTeam.tournament_id == tournament.id)
        )
    )
    by_team = {row.team_id: row for row in rows}
    by_team[second.id].seed = 1
    by_team[first.id].seed = 2
    await session.flush()

    entries = await queries.list_tournament_teams(session, tournament.id)
    assert [entry.team.id for entry in entries] == [second.id, first.id]
    assert [entry.tournament_team.seed for entry in entries] == [1, 2]


async def test_get_bracket_matches_sorted(session: AsyncSession) -> None:
    season = await make_season(session)
    a, b, c, d = [await make_team(session) for _ in range(4)]
    cup = await make_tournament(session, season, type=TournamentType.CUP, teams=[a, b, c, d])
    second_slot = await make_match(session, cup, a, b, round=1, bracket_slot=2)
    first_slot = await make_match(session, cup, c, d, round=1, bracket_slot=1)
    final = await make_match(session, cup, None, None, round=2, bracket_slot=1)

    matches = await queries.get_bracket_matches(session, cup.id)
    assert [match.id for match in matches] == [first_slot.id, second_slot.id, final.id]



async def test_get_tournament_leaders(session: AsyncSession) -> None:
    season = await make_season(session)
    division = await make_division(session, level=1)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, division=division, teams=[home, away])
    scorer = await make_player(session, last_name="Голев")
    assister = await make_player(session, last_name="Пасов")
    match = await make_match(session, league, home, away, home_score=1, away_score=0)
    session.add_all(
        [
            MatchLineup(match_id=match.id, player_id=scorer.id, team_id=home.id),
            MatchLineup(match_id=match.id, player_id=assister.id, team_id=home.id),
            MatchEvent(
                match_id=match.id,
                team_id=home.id,
                type=EventType.GOAL,
                player_id=scorer.id,
                assist_player_id=assister.id,
            ),
        ]
    )
    await session.flush()

    leaders = await queries.get_tournament_leaders(session, league.id)
    assert [line.player.id for line in leaders.goals] == [scorer.id]
    assert leaders.goals[0].value == 1 and leaders.goals[0].place == 1
    assert leaders.goals[0].team is not None and leaders.goals[0].team.id == home.id
    assert [line.player.id for line in leaders.assists] == [assister.id]
    assert {line.player.id for line in leaders.goal_contributions} == {scorer.id, assister.id}


async def test_collect_match_rows(session: AsyncSession, world: World) -> None:
    venue = await make_venue(session)
    world.m1.venue_id = venue.id
    await session.flush()

    rows = await queries.collect_match_rows(session, [world.m1, world.m2])
    assert [row.match.id for row in rows] == [world.m1.id, world.m2.id]
    assert rows[0].tournament.id == world.league.id
    assert rows[0].home_team is not None and rows[0].home_team.id == world.a.id
    assert rows[0].venue is not None and rows[0].venue.id == venue.id
    assert rows[1].venue is None
    assert await queries.collect_match_rows(session, []) == []


async def test_get_match_detail(session: AsyncSession) -> None:
    season = await make_season(session)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, teams=[home, away])
    venue = await make_venue(session)
    referee = await make_user(session, role=UserRole.REFEREE)
    scorer = await make_player(session)
    goalkeeper = await make_player(session)
    mvp = await make_player(session)
    match = await make_match(session, league, home, away, home_score=1, away_score=0)
    match.venue_id = venue.id
    match.mvp_player_id = mvp.id
    session.add_all(
        [
            MatchLineup(
                match_id=match.id, player_id=goalkeeper.id, team_id=home.id, is_goalkeeper=True
            ),
            MatchLineup(match_id=match.id, player_id=scorer.id, team_id=home.id),
            MatchReferee(match_id=match.id, user_id=referee.id),
            MatchEvent(
                match_id=match.id,
                team_id=home.id,
                type=EventType.GOAL,
                player_id=scorer.id,
                minute=7,
            ),
        ]
    )
    await session.flush()

    detail = await queries.get_match_detail(session, match.id)
    assert detail.match.id == match.id
    assert detail.tournament.id == league.id
    assert detail.home_team is not None and detail.home_team.id == home.id
    assert detail.away_team is not None and detail.away_team.id == away.id
    assert detail.venue is not None and detail.venue.id == venue.id
    assert [user.id for user in detail.referees] == [referee.id]
    assert detail.mvp is not None and detail.mvp.id == mvp.id
    assert {entry.player.id for entry in detail.lineups} == {goalkeeper.id, scorer.id}
    assert detail.events[0].player.id == scorer.id
    assert detail.events[0].event.minute == 7
    assert detail.events[0].assist is None



# --- Игроки, статистика и главная (задачи 3.5–3.6) -------------------------------------------


async def test_list_players_search_and_free_agent(session: AsyncSession, world: World) -> None:
    free = await make_player(session, last_name="Свободный", first_name="Пётр")
    occupied = await make_player(session, last_name="Занятый")
    await make_membership(
        session, occupied, world.a, world.season, joined_on=world.season.start_date
    )

    items, total = await queries.list_players(session)
    assert total == 2 and [p.id for p in items] == [occupied.id, free.id]

    items, total = await queries.list_players(session, free_agent=True)
    assert total == 1 and items[0].id == free.id

    items, total = await queries.list_players(session, search="свобод")  # регистр не важен
    assert total == 1 and items[0].id == free.id


async def test_list_player_matches_pagination(session: AsyncSession, world: World) -> None:
    player = await make_player(session)
    session.add(MatchLineup(match_id=world.m1.id, player_id=player.id, team_id=world.a.id))
    session.add(MatchLineup(match_id=world.m3.id, player_id=player.id, team_id=world.b.id))
    await session.flush()

    items, total = await queries.list_player_matches(session, player.id)
    assert total == 2 and [m.id for m in items] == [world.m3.id, world.m1.id]

    items, total = await queries.list_player_matches(session, player.id, limit=1, offset=1)
    assert total == 2 and [m.id for m in items] == [world.m1.id]


async def test_get_home_season_current_or_latest(session: AsyncSession) -> None:
    assert await queries.get_home_season(session) is None

    await make_season(
        session, year=2024, start_date=date(2024, 2, 1), end_date=date(2024, 6, 30)
    )
    newer = await make_season(
        session, year=2025, start_date=date(2025, 2, 1), end_date=date(2025, 6, 30)
    )
    assert (await queries.get_home_season(session)).id == newer.id

    current = await make_season(
        session, year=2026, start_date=date(2026, 2, 1), end_date=date(2026, 6, 30),
        is_current=True,
    )  # fmt: skip
    assert (await queries.get_home_season(session)).id == current.id


async def test_list_recent_and_upcoming_matches(session: AsyncSession, world: World) -> None:
    recent = await queries.list_recent_matches(session, season_id=world.season.id)
    assert [m.id for m in recent] == [world.m3.id, world.m1.id]

    upcoming = await queries.list_upcoming_matches(session, season_id=world.season.id, now=at(1))
    assert [m.id for m in upcoming] == [world.m2.id, world.m4.id]


async def test_get_player_stats_report(session: AsyncSession, world: World) -> None:
    scorer = await make_player(session)
    session.add(MatchLineup(match_id=world.m1.id, player_id=scorer.id, team_id=world.a.id))
    session.add(
        MatchEvent(match_id=world.m1.id, team_id=world.a.id, type=EventType.GOAL, player_id=scorer.id)
    )
    await session.flush()

    report = await queries.get_player_stats_report(session, scorer.id)
    assert report.total.games == 1 and report.total.goals == 1
    assert [item.tournament.id for item in report.tournaments] == [world.league.id]
    assert [item.season.id for item in report.seasons] == [world.season.id]
    assert report.seasons[0].stats.goals == 1


async def test_get_player_stats_report_without_matches(session: AsyncSession) -> None:
    player = await make_player(session)
    report = await queries.get_player_stats_report(session, player.id)
    assert report.total.games == 0
    assert report.seasons == [] and report.tournaments == []



async def test_get_player_awards_overview(session: AsyncSession) -> None:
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
    await make_player_award(session, award_type, season, scorer, tournament=league, team=home)

    items = await queries.get_player_awards_overview(session, scorer.id)
    assert {item.source for item in items} == {
        queries.AwardSource.AUTO,
        queries.AwardSource.MANUAL,
    }
    assert all(item.player.id == scorer.id for item in items)
    auto = [item for item in items if item.source == queries.AwardSource.AUTO]
    assert {item.category for item in auto} == {"goals", "goal_contributions"}
    manual = [item for item in items if item.source == queries.AwardSource.MANUAL]
    assert manual[0].award_type == "MVP сезона"


async def test_get_stats_leaders_team_ignores_non_played_matches(
    session: AsyncSession, world: World
) -> None:
    """Команда в рейтинге считается только по сыгранным матчам (finished без технического)."""
    scorer = await make_player(session, last_name="Голев")
    other_team = await make_team(session)
    session.add(MatchLineup(match_id=world.m1.id, player_id=scorer.id, team_id=world.a.id))
    session.add(
        MatchEvent(match_id=world.m1.id, team_id=world.a.id, type=EventType.GOAL, player_id=scorer.id)
    )
    # матч отменён: состав в другой команде не должен менять команду в рейтинге
    cancelled = await make_match(
        session, world.league, other_team, world.c, round=4, status=MatchStatus.CANCELLED
    )
    session.add(MatchLineup(match_id=cancelled.id, player_id=scorer.id, team_id=other_team.id))
    await session.flush()

    leaders, total = await queries.get_stats_leaders(
        session, "goals", tournament_id=world.league.id
    )
    assert [line.player.id for line in leaders] == [scorer.id]
    assert total == 1  # всего игроков с ненулевым показателем (задача 4.3)
    assert leaders[0].team is not None and leaders[0].team.id == world.a.id


async def test_get_stats_leaders_with_team(session: AsyncSession, world: World) -> None:
    scorer = await make_player(session, last_name="Голев")
    session.add(MatchLineup(match_id=world.m1.id, player_id=scorer.id, team_id=world.a.id))
    session.add_all(
        [
            MatchEvent(match_id=world.m1.id, team_id=world.a.id, type=EventType.GOAL, player_id=scorer.id),
            MatchEvent(match_id=world.m1.id, team_id=world.a.id, type=EventType.GOAL, player_id=scorer.id),
        ]
    )
    await session.flush()

    leaders, total = await queries.get_stats_leaders(
        session, "goals", tournament_id=world.league.id
    )
    assert [line.player.id for line in leaders] == [scorer.id]
    assert (leaders[0].place, leaders[0].value) == (1, 2)
    assert total == 1
    assert leaders[0].team is not None and leaders[0].team.id == world.a.id

    by_season, season_total = await queries.get_stats_leaders(
        session, "goals", season_id=world.season.id
    )
    assert by_season[0].player.id == scorer.id
    assert season_total == 1
    assert by_season[0].team is not None and by_season[0].team.id == world.a.id

# --- Выборки панели админа (этап 3 fix_plan: 3.1–3.4) ---------------------------------------


async def test_list_admin_teams_with_account_captain_and_search(session: AsyncSession) -> None:
    team_a = await make_team(session, name="Альфа")
    team_b = await make_team(session, name="Бета")
    captain = await make_player(session)
    team_a.captain_player_id = captain.id
    await session.flush()
    account = await make_user(session, login="team-alfa", role=UserRole.CAPTAIN, team=team_a)

    rows, total = await queries.list_admin_teams(session)
    assert total == 2
    assert [row.team.name for row in rows] == ["Альфа", "Бета"]
    assert rows[0].account is not None and rows[0].account.id == account.id
    assert rows[0].captain is not None and rows[0].captain.id == captain.id
    assert rows[1].account is None and rows[1].captain is None

    found, found_total = await queries.list_admin_teams(session, search="альф")
    assert found_total == 1 and found[0].team.id == team_a.id
    assert team_b.id != team_a.id


async def test_list_team_memberships_for_season_includes_closed(
    session: AsyncSession, world: World
) -> None:
    player = await make_player(session)
    active = await make_membership(session, player, world.a, world.season)
    closed = await make_membership(
        session,
        await make_player(session),
        world.a,
        world.season,
        joined_on=world.season.start_date,
        left_on=world.season.end_date,
        left_via=LeftVia.SEASON_END,
    )

    entries = await queries.list_team_memberships_for_season(session, world.a.id, world.season.id)
    membership_ids = {entry.membership.id for entry in entries}
    assert {active.id, closed.id} <= membership_ids
    assert all(entry.membership.team_id == world.a.id for entry in entries)


async def test_list_admin_players_filters(session: AsyncSession, world: World) -> None:
    in_team = await make_player(session, last_name="Командный", is_legionnaire=True)
    await make_membership(session, in_team, world.a, world.season)
    free = await make_player(session, last_name="Свободный")

    rows, total = await queries.list_admin_players(session)
    assert total == 2
    by_id = {row.player.id: row for row in rows}
    assert by_id[in_team.id].team is not None and by_id[in_team.id].team.id == world.a.id
    assert by_id[free.id].team is None

    team_rows, team_total = await queries.list_admin_players(session, team_id=world.a.id)
    assert team_total == 1 and team_rows[0].player.id == in_team.id

    free_rows, free_total = await queries.list_admin_players(session, free_agent=True)
    assert free_total == 1 and free_rows[0].player.id == free.id

    legionnaire_rows, legionnaire_total = await queries.list_admin_players(session, legionnaire=True)
    assert legionnaire_total == 1 and legionnaire_rows[0].player.id == in_team.id

    not_legionnaire_rows, not_legionnaire_total = await queries.list_admin_players(
        session, legionnaire=False
    )
    assert not_legionnaire_total == 1 and not_legionnaire_rows[0].player.id == free.id


async def test_list_admin_match_rows_includes_referee(
    session: AsyncSession, world: World
) -> None:
    referee = await make_user(session, login="ref-rows", role=UserRole.REFEREE)
    session.add(MatchReferee(match_id=world.m2.id, user_id=referee.id))
    await session.flush()

    rows = await queries.list_admin_match_rows(session, [world.m1, world.m2, world.m4])
    by_id = {row.match_row.match.id: row for row in rows}
    assert by_id[world.m1.id].protocol_status == ProtocolStatus.CLOSED
    assert by_id[world.m1.id].referee is None
    assert by_id[world.m2.id].referee is not None
    assert by_id[world.m2.id].referee.id == referee.id
    assert by_id[world.m4.id].referee is None

    assert await queries.list_admin_match_rows(session, []) == []
