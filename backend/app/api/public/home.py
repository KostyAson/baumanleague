"""Публичный эндпоинт главной страницы (ТЗ, раздел 5, п. 1, раздел 10).

Главная грузится одним запросом: сезон (текущий, иначе последний), ближайшие матчи, последние
результаты и краткие таблицы дивизионов (топ-5 строк каждой лиги сезона). Только чтение.
"""

from fastapi import APIRouter

from app.api.deps import SessionDep
from app.api.public.matches import to_match_item
from app.models.enums import TournamentType
from app.schemas.home import HomeLeagueStandings, HomeOut
from app.schemas.season import DivisionRef, SeasonListItem, TeamRef, TournamentRef
from app.schemas.tournament import StandingRowOut
from app.services import queries
from app.services.standings import StandingRow, get_standings

router = APIRouter(tags=["home"])

UPCOMING_LIMIT = 5  # ближайшие матчи на главной
RECENT_LIMIT = 5  # последние результаты на главной
STANDINGS_LIMIT = 5  # строк таблицы в краткой таблице дивизиона


def _standing_out(row: StandingRow, teams: dict[int, object]) -> StandingRowOut:
    return StandingRowOut(
        position=row.position,
        team=TeamRef.model_validate(teams[row.team_id]),
        played=row.played,
        won=row.won,
        drawn=row.drawn,
        lost=row.lost,
        goals_for=row.goals_for,
        goals_against=row.goals_against,
        goal_difference=row.goal_difference,
        points=row.points,
        form=row.form,
    )


@router.get("/home", response_model=HomeOut, summary="Главная страница")
async def get_home(session: SessionDep) -> HomeOut:
    """Данные главной страницы одним запросом (ТЗ, 5 п. 1)."""
    season = await queries.get_home_season(session)
    if season is None:
        return HomeOut(season=None, upcoming=[], recent=[], standings=[])

    upcoming = await queries.list_upcoming_matches(session, season_id=season.id, limit=UPCOMING_LIMIT)
    recent = await queries.list_recent_matches(session, season_id=season.id, limit=RECENT_LIMIT)
    upcoming_rows = await queries.collect_match_rows(session, upcoming)
    recent_rows = await queries.collect_match_rows(session, recent)

    leagues = [
        row
        for row in await queries.get_season_tournaments(session, season.id)
        if row.tournament.type == TournamentType.LEAGUE
    ]
    standings: list[HomeLeagueStandings] = []
    for league in leagues:
        rows = (await get_standings(session, league.tournament.id))[:STANDINGS_LIMIT]
        teams = await queries.load_teams(session, [row.team_id for row in rows])
        standings.append(
            HomeLeagueStandings(
                tournament=TournamentRef.model_validate(league.tournament),
                division=DivisionRef.model_validate(league.division) if league.division else None,
                standings=[_standing_out(row, teams) for row in rows],
            )
        )

    return HomeOut(
        season=SeasonListItem.model_validate(season),
        upcoming=[to_match_item(row) for row in upcoming_rows],
        recent=[to_match_item(row) for row in recent_rows],
        standings=standings,
    )
