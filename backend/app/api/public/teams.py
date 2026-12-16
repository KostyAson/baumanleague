"""Публичные эндпоинты команд (ТЗ, раздел 5, п. 7, раздел 10).

Список команд с поиском, профиль команды (логотип, общее фото, капитан, текущий дивизион,
трофеи), заявка на сезон с номерами, статистика команды в турнире и матчи команды. Только чтение,
без авторизации.
"""

from fastapi import APIRouter, Query

from app.api.deps import PaginationDep, SessionDep
from app.api.public.matches import to_match_item
from app.schemas.common import ErrorResponse, Page
from app.schemas.season import (
    DivisionRef,
    PlayerRef,
    SeasonListItem,
    TeamRef,
    TournamentRef,
)
from app.schemas.team import (
    SquadPlayer,
    TeamDetail,
    TeamListItem,
    TeamMatches,
    TeamPlayerStatOut,
    TeamSquad,
    TeamTournamentStatsOut,
    TrophyOut,
)
from app.schemas.tournament import StandingRowOut
from app.services import history, queries
from app.services.seasons import get_current_season, get_season
from app.services.teams import get_team
from app.services.tournaments import get_tournament

router = APIRouter(prefix="/teams", tags=["teams"])

_TEAM_NOT_FOUND = {404: {"model": ErrorResponse, "description": "Команда не найдена"}}
_TEAM_OR_TOURNAMENT_NOT_FOUND = {
    404: {"model": ErrorResponse, "description": "Команда или турнир не найдены"}
}


def _trophy_out(trophy: history.Trophy) -> TrophyOut:
    return TrophyOut(
        tournament_id=trophy.tournament_id,
        name=trophy.name,
        type=trophy.type,
        season_id=trophy.season_id,
        season_name=trophy.season_name,
        place=trophy.place,
    )


@router.get("", response_model=Page[TeamListItem], summary="Список команд")
async def list_teams(
    session: SessionDep,
    pagination: PaginationDep,
    search: str | None = Query(default=None, description="Поиск по названию"),
) -> Page[TeamListItem]:
    """Команды с поиском по названию и пагинацией (ТЗ, 5 п. 7)."""
    teams, total = await queries.list_teams(
        session, search=search, limit=pagination.limit, offset=pagination.offset
    )
    return Page[TeamListItem](
        items=[TeamListItem.model_validate(team) for team in teams],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get("/{team_id}", response_model=TeamDetail, responses=_TEAM_NOT_FOUND)
async def get_team_detail(team_id: int, session: SessionDep) -> TeamDetail:
    """Профиль команды: логотип, общее фото, капитан, текущий дивизион и трофеи (ТЗ, 5 п. 7)."""
    team = await get_team(session, team_id)
    captain = await queries.get_team_captain(session, team)
    division = await queries.get_team_current_division(session, team.id)
    trophies = await history.get_team_trophies(session, team.id)
    return TeamDetail(
        id=team.id,
        name=team.name,
        short_name=team.short_name,
        logo_url=team.logo_url,
        photo_url=team.photo_url,
        captain=PlayerRef.model_validate(captain) if captain else None,
        division=DivisionRef.model_validate(division) if division else None,
        trophies=[_trophy_out(trophy) for trophy in trophies],
    )


@router.get("/{team_id}/squad", response_model=TeamSquad, responses=_TEAM_NOT_FOUND)
async def get_team_squad(
    team_id: int,
    session: SessionDep,
    season: int | None = Query(default=None, description="Сезон; по умолчанию текущий"),
) -> TeamSquad:
    """Заявка команды на сезон с номерами (ТЗ, 5 п. 7). По умолчанию — текущий сезон."""
    await get_team(session, team_id)
    season_obj = (
        await get_season(session, season) if season is not None else await get_current_season(session)
    )
    entries = await queries.get_team_squad(session, team_id, season_obj.id)
    return TeamSquad(
        season=SeasonListItem.model_validate(season_obj),
        players=[
            SquadPlayer(
                player=PlayerRef.model_validate(entry.player),
                shirt_number=entry.membership.shirt_number,
                photo_url=entry.player.photo_url,
                birth_date=entry.player.birth_date,
            )
            for entry in entries
        ],
    )


@router.get(
    "/{team_id}/tournaments/{tournament_id}/stats",
    response_model=TeamTournamentStatsOut,
    responses=_TEAM_OR_TOURNAMENT_NOT_FOUND,
)
async def get_team_tournament_stats(
    team_id: int,
    tournament_id: int,
    session: SessionDep,
    limit: int = Query(
        default=5, ge=1, le=50, description="Сколько лучших игроков в каждой метрике"
    ),
) -> TeamTournamentStatsOut:
    """Статистика команды в турнире (ТЗ, раздел 7): строка таблицы и лучшие бомбардиры и ассистенты.

    Строка турнирной таблицы есть только у лиги; у кубка и суперкубка `standing = null`. Лидеры —
    игроки команды с ненулевым показателем, не больше `limit` в каждой метрике (задача 4.1).
    """
    team = await get_team(session, team_id)
    tournament = await get_tournament(session, tournament_id)
    stats = await queries.get_team_tournament_stats(
        session, team.id, tournament.id, leaders_limit=limit
    )
    team_ref = TeamRef.model_validate(team)
    standing = (
        StandingRowOut(
            position=stats.standing.position,
            team=team_ref,
            played=stats.standing.played,
            won=stats.standing.won,
            drawn=stats.standing.drawn,
            lost=stats.standing.lost,
            goals_for=stats.standing.goals_for,
            goals_against=stats.standing.goals_against,
            goal_difference=stats.standing.goal_difference,
            points=stats.standing.points,
            form=stats.standing.form,
        )
        if stats.standing is not None
        else None
    )

    def line(entry: queries.PlayerStatLine, metric: str) -> TeamPlayerStatOut:
        return TeamPlayerStatOut(
            player=PlayerRef.model_validate(entry.player),
            value=getattr(entry.stats, metric),
            games=entry.stats.games,
        )

    return TeamTournamentStatsOut(
        team=team_ref,
        tournament=TournamentRef.model_validate(tournament),
        standing=standing,
        top_scorers=[line(entry, "goals") for entry in stats.top_scorers],
        top_assists=[line(entry, "assists") for entry in stats.top_assists],
    )


@router.get("/{team_id}/matches", response_model=TeamMatches, responses=_TEAM_NOT_FOUND)
async def get_team_matches(
    team_id: int,
    session: SessionDep,
    season: int | None = Query(default=None, description="Сезон"),
    limit: int = Query(default=5, ge=1, le=50, description="Сколько матчей в каждом списке"),
) -> TeamMatches:
    """Последние и ближайшие матчи команды (ТЗ, 5 п. 7), с фильтром по сезону."""
    await get_team(session, team_id)
    recent = await queries.get_team_recent_matches(session, team_id, limit=limit, season_id=season)
    upcoming = await queries.get_team_upcoming_matches(
        session, team_id, limit=limit, season_id=season
    )
    recent_rows = await queries.collect_match_rows(session, recent)
    upcoming_rows = await queries.collect_match_rows(session, upcoming)
    return TeamMatches(
        recent=[to_match_item(row) for row in recent_rows],
        upcoming=[to_match_item(row) for row in upcoming_rows],
    )
