"""Публичные эндпоинты матчей (ТЗ, разделы 3.7, 5 п. 4, 5, 10).

Расписание и результаты с фильтрами и страница матча: команды, счёт, пенальти, технический
результат, дата, площадка, судьи, составы с отметкой вратаря, события с ассистентами и минутами,
MVP. Только чтение, без авторизации.
"""

from datetime import date

from fastapi import APIRouter, Query

from app.api.deps import PaginationDep, SessionDep
from app.models import Team
from app.models.enums import MatchStatus
from app.schemas.common import ErrorResponse, Page
from app.schemas.match import (
    MatchDetail,
    MatchEventOut,
    MatchLineupPlayer,
    MatchListItem,
    MatchTeamLineup,
    RefereeOut,
    VenueRef,
)
from app.schemas.season import PlayerRef, TeamRef, TournamentRef
from app.services import queries

router = APIRouter(prefix="/matches", tags=["matches"])

_MATCH_NOT_FOUND = {404: {"model": ErrorResponse, "description": "Матч не найден"}}


def to_match_item(row: queries.MatchRow) -> MatchListItem:
    """Представление матча для списков расписания и результатов (общее для команд и матчей)."""
    match = row.match
    return MatchListItem(
        id=match.id,
        tournament=TournamentRef.model_validate(row.tournament),
        round=match.round,
        home_team=TeamRef.model_validate(row.home_team) if row.home_team else None,
        away_team=TeamRef.model_validate(row.away_team) if row.away_team else None,
        scheduled_at=match.scheduled_at,
        venue=VenueRef.model_validate(row.venue) if row.venue else None,
        status=match.status,
        home_score=match.home_score,
        away_score=match.away_score,
        home_penalties=match.home_penalties,
        away_penalties=match.away_penalties,
        technical_result=match.technical_result,
    )


@router.get("", response_model=Page[MatchListItem], summary="Расписание и результаты")
async def list_matches(
    session: SessionDep,
    pagination: PaginationDep,
    season: int | None = Query(default=None, description="Сезон"),
    tournament: int | None = Query(default=None, description="Турнир"),
    round: int | None = Query(default=None, ge=1, description="Тур лиги или раунд кубка"),
    team: int | None = Query(default=None, description="Команда (хозяева или гости)"),
    date_from: date | None = Query(default=None, description="Дата матча от (по часовому поясу лиги)"),
    date_to: date | None = Query(default=None, description="Дата матча до (по часовому поясу лиги)"),
    status: MatchStatus | None = Query(default=None, description="Статус матча"),
    order: queries.MatchOrder = Query(
        default=queries.MatchOrder.ASC,
        description="Порядок по дате матча: asc — от старых к новым (по умолчанию), desc — наоборот",
    ),
) -> Page[MatchListItem]:
    """Матчи с фильтрами и пагинацией (ТЗ, 3.7, 5 п. 4).

    Сортировка по дате матча (без даты — в конце), затем по id; направление задаёт `order`
    (задача 4.4).
    """
    items, total = await queries.list_matches(
        session,
        season_id=season,
        tournament_id=tournament,
        round_number=round,
        team_id=team,
        date_from=date_from,
        date_to=date_to,
        status=status,
        order=order,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    rows = await queries.collect_match_rows(session, items)
    return Page[MatchListItem](
        items=[to_match_item(row) for row in rows],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


def to_match_detail(detail: queries.MatchDetail) -> MatchDetail:
    """Представление страницы матча (общее для публичного API и панели судьи, задача 4.11)."""
    match = detail.match

    teams: dict[int, Team] = {}
    if detail.home_team is not None:
        teams[detail.home_team.id] = detail.home_team
    if detail.away_team is not None:
        teams[detail.away_team.id] = detail.away_team

    grouped: dict[int, list[MatchLineupPlayer]] = {}
    for entry in detail.lineups:
        grouped.setdefault(entry.lineup.team_id, []).append(
            MatchLineupPlayer(
                player=PlayerRef.model_validate(entry.player),
                shirt_number=entry.lineup.shirt_number,
                is_goalkeeper=entry.lineup.is_goalkeeper,
            )
        )
    lineups = [
        MatchTeamLineup(team=TeamRef.model_validate(team), players=grouped[team.id])
        for team in (detail.home_team, detail.away_team)
        if team is not None and team.id in grouped
    ]

    events = [
        MatchEventOut(
            type=entry.event.type,
            team=TeamRef.model_validate(teams[entry.event.team_id]),
            minute=entry.event.minute,
            player=PlayerRef.model_validate(entry.player),
            assist=PlayerRef.model_validate(entry.assist) if entry.assist else None,
        )
        for entry in detail.events
        if entry.event.team_id in teams
    ]

    return MatchDetail(
        id=match.id,
        tournament=TournamentRef.model_validate(detail.tournament),
        round=match.round,
        bracket_slot=match.bracket_slot,
        home_team=TeamRef.model_validate(detail.home_team) if detail.home_team else None,
        away_team=TeamRef.model_validate(detail.away_team) if detail.away_team else None,
        scheduled_at=match.scheduled_at,
        venue=VenueRef.model_validate(detail.venue) if detail.venue else None,
        status=match.status,
        protocol_status=match.protocol_status,
        home_score=match.home_score,
        away_score=match.away_score,
        home_penalties=match.home_penalties,
        away_penalties=match.away_penalties,
        technical_result=match.technical_result,
        mvp=PlayerRef.model_validate(detail.mvp) if detail.mvp else None,
        referee_name=match.referee_name,
        referees=[RefereeOut(id=user.id, full_name=user.full_name) for user in detail.referees],
        lineups=lineups,
        events=events,
    )


@router.get("/{match_id}", response_model=MatchDetail, responses=_MATCH_NOT_FOUND)
async def get_match_detail(match_id: int, session: SessionDep) -> MatchDetail:
    """Страница матча (ТЗ, 5 п. 5): команды, счёт, составы, события, судьи и MVP."""
    return to_match_detail(await queries.get_match_detail(session, match_id))

