"""Публичные эндпоинты сезонов (ТЗ, разделы 5 п. 2, 10).

Список сезонов и страница сезона: сам сезон, его турниры с дивизионом и победителем, личные
награды сезона. Только чтение, без авторизации.
"""

from fastapi import APIRouter

from app.api.deps import PaginationDep, SessionDep
from app.schemas.common import ErrorResponse, Page
from app.schemas.season import (
    DivisionRef,
    PlayerRef,
    SeasonAward,
    SeasonDetail,
    SeasonListItem,
    SeasonTournament,
    TeamRef,
    TournamentRef,
)
from app.services import queries
from app.services.seasons import get_season

router = APIRouter(prefix="/seasons", tags=["seasons"])

_SEASON_NOT_FOUND = {404: {"model": ErrorResponse, "description": "Сезон не найден"}}


def _tournament_out(row: queries.SeasonTournament) -> SeasonTournament:
    tournament = row.tournament
    return SeasonTournament(
        id=tournament.id,
        type=tournament.type,
        name=tournament.name,
        status=tournament.status,
        rounds_count=tournament.rounds_count,
        division=DivisionRef.model_validate(row.division) if row.division else None,
        winner=TeamRef.model_validate(row.winner) if row.winner else None,
    )


def _award_out(item: queries.SeasonAward) -> SeasonAward:
    return SeasonAward(
        source=item.source,
        player=PlayerRef.model_validate(item.player),
        team=TeamRef.model_validate(item.team) if item.team else None,
        tournament=TournamentRef.model_validate(item.tournament) if item.tournament else None,
        category=item.category,
        value=item.value,
        games=item.games,
        award_type=item.award_type,
    )


@router.get("", response_model=Page[SeasonListItem], summary="Список сезонов")
async def list_seasons(session: SessionDep, pagination: PaginationDep) -> Page[SeasonListItem]:
    """Список сезонов от новых к старым (страница истории, ТЗ, 5 п. 2)."""
    seasons, total = await queries.list_seasons(
        session, limit=pagination.limit, offset=pagination.offset
    )
    return Page[SeasonListItem](
        items=[SeasonListItem.model_validate(season) for season in seasons],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get("/{season_id}", response_model=SeasonDetail, responses=_SEASON_NOT_FOUND)
async def get_season_detail(season_id: int, session: SessionDep) -> SeasonDetail:
    """Сезон, его турниры с победителями и личные награды (ТЗ, 5 п. 2)."""
    season = await get_season(session, season_id)
    tournaments = await queries.get_season_tournaments(session, season.id)
    awards = await queries.get_season_awards_overview(session, season.id)
    return SeasonDetail(
        id=season.id,
        year=season.year,
        half=season.half,
        name=season.name,
        start_date=season.start_date,
        end_date=season.end_date,
        is_current=season.is_current,
        tournaments=[_tournament_out(row) for row in tournaments],
        awards=[_award_out(item) for item in awards],
    )
