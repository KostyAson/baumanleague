"""Публичные эндпоинты турниров (ТЗ, разделы 3.3–3.5, 5 п. 3, 10).

Страница турнира: сам турнир с участниками, таблица лиги (для таблицы), сетка кубка (для кубка)
и лидеры турнира по основным метрикам. Только чтение, без авторизации.
"""

from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.core.errors import AppError
from app.models.enums import TournamentType
from app.schemas.common import ErrorResponse
from app.schemas.season import DivisionRef, PlayerRef, TeamRef
from app.schemas.tournament import (
    BracketMatchOut,
    BracketRoundOut,
    LeaderEntry,
    StandingRowOut,
    TournamentBracket,
    TournamentDetail,
    TournamentStats,
    TournamentTeamItem,
)
from app.services import queries
from app.services.catalog import get_division
from app.services.standings import get_standings
from app.services.teams import get_team
from app.services.tournaments import get_tournament

router = APIRouter(prefix="/tournaments", tags=["tournaments"])

_TOURNAMENT_NOT_FOUND = {404: {"model": ErrorResponse, "description": "Турнир не найден"}}


@router.get("/{tournament_id}", response_model=TournamentDetail, responses=_TOURNAMENT_NOT_FOUND)
async def get_tournament_detail(tournament_id: int, session: SessionDep) -> TournamentDetail:
    """Турнир: тип, дивизион, статус, победитель и участники (ТЗ, 5 п. 3)."""
    tournament = await get_tournament(session, tournament_id)
    division = await get_division(session, tournament.division_id) if tournament.division_id else None
    winner = await get_team(session, tournament.winner_team_id) if tournament.winner_team_id else None
    participants = await queries.list_tournament_teams(session, tournament.id)
    return TournamentDetail(
        id=tournament.id,
        type=tournament.type,
        name=tournament.name,
        status=tournament.status,
        rounds_count=tournament.rounds_count,
        division=DivisionRef.model_validate(division) if division else None,
        winner=TeamRef.model_validate(winner) if winner else None,
        teams=[
            TournamentTeamItem(
                team=TeamRef.model_validate(entry.team),
                seed=entry.tournament_team.seed,
                has_bye=entry.tournament_team.has_bye,
            )
            for entry in participants
        ],
    )


@router.get(
    "/{tournament_id}/standings",
    response_model=list[StandingRowOut],
    responses=_TOURNAMENT_NOT_FOUND,
)
async def get_tournament_standings(tournament_id: int, session: SessionDep) -> list[StandingRowOut]:
    """Турнирная таблица лиги (ТЗ, 3.3, 5 п. 3). У не-лиги таблицы нет (`NOT_A_LEAGUE`)."""
    rows = await get_standings(session, tournament_id)
    teams = await queries.load_teams(session, [row.team_id for row in rows])
    return [
        StandingRowOut(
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
        for row in rows
    ]


@router.get(
    "/{tournament_id}/bracket", response_model=TournamentBracket, responses=_TOURNAMENT_NOT_FOUND
)
async def get_tournament_bracket(tournament_id: int, session: SessionDep) -> TournamentBracket:
    """Сетка кубка по раундам и слотам (ТЗ, 3.4, 5 п. 3). У не-кубка сетки нет (`NOT_A_CUP`)."""
    tournament = await get_tournament(session, tournament_id)
    if tournament.type != TournamentType.CUP:
        raise AppError("NOT_A_CUP", "Сетка строится только для кубка")
    matches = await queries.get_bracket_matches(session, tournament.id)
    rows = await queries.collect_match_rows(session, matches)

    rounds: dict[int, list[BracketMatchOut]] = {}
    for row in rows:
        match = row.match
        if match.bracket_slot is None:
            continue
        rounds.setdefault(match.round, []).append(
            BracketMatchOut(
                id=match.id,
                slot=match.bracket_slot,
                home_team=TeamRef.model_validate(row.home_team) if row.home_team else None,
                away_team=TeamRef.model_validate(row.away_team) if row.away_team else None,
                home_score=match.home_score,
                away_score=match.away_score,
                home_penalties=match.home_penalties,
                away_penalties=match.away_penalties,
                status=match.status,
            )
        )
    return TournamentBracket(
        rounds=[BracketRoundOut(round=number, matches=rounds[number]) for number in sorted(rounds)]
    )


@router.get(
    "/{tournament_id}/stats", response_model=TournamentStats, responses=_TOURNAMENT_NOT_FOUND
)
async def get_tournament_stats(
    tournament_id: int,
    session: SessionDep,
    limit: int = Query(default=10, ge=1, le=100, description="Сколько лидеров в каждой метрике"),
) -> TournamentStats:
    """Лидеры турнира по голам, передачам и «гол+пас» (ТЗ, 5 п. 3, 7)."""
    leaders = await queries.get_tournament_leaders(session, tournament_id, limit=limit)

    def entry(line: queries.LeaderLine) -> LeaderEntry:
        return LeaderEntry(
            place=line.place,
            player=PlayerRef.model_validate(line.player),
            team=TeamRef.model_validate(line.team) if line.team else None,
            value=line.value,
            games=line.games,
        )

    return TournamentStats(
        goals=[entry(line) for line in leaders.goals],
        assists=[entry(line) for line in leaders.assists],
        goal_contributions=[entry(line) for line in leaders.goal_contributions],
    )
