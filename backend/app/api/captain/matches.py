"""Панель капитана: матчи команды и состав на матч (ТЗ, 4.3, 3.7, раздел 8; задача 4.12).

Доступ только для аккаунта команды (зависимость `CaptainTeam`). Капитан видит матчи своей команды
с незакрытым протоколом и может выставить состав только на свою команду и только до начала матча
(`LINEUP_LOCKED`, вопрос 3 ТЗ).
"""

from datetime import UTC, datetime

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import CaptainTeam, CurrentUser, PaginationDep, SessionDep
from app.api.public.matches import to_match_item
from app.core.errors import AppError
from app.models import MatchLineup, Player
from app.models.enums import ProtocolStatus
from app.schemas.common import ErrorResponse, Page
from app.schemas.match import (
    CaptainLineupOut,
    LineupUpdate,
    MatchLineupPlayer,
    MatchListItem,
    SquadCandidatePlayer,
)
from app.schemas.season import PlayerRef, TeamRef
from app.services import protocol, queries, schedule

router = APIRouter(prefix="/captain/matches", tags=["captain: matches"])

_ERRORS = {
    400: {"model": ErrorResponse, "description": "Команда не участвует в матче"},
    403: {"model": ErrorResponse, "description": "Можно менять только свой состав"},
    404: {"model": ErrorResponse, "description": "Матч или команда не найдены"},
    409: {"model": ErrorResponse, "description": "Конфликт (закрытый протокол, состав заблокирован)"},
    422: {"model": ErrorResponse, "description": "Ошибка валидации"},
}


async def _lineup_out(session: SessionDep, match, team) -> CaptainLineupOut:
    """Текущий состав команды, доступные игроки и признак блокировки (ТЗ, 4.3; задача 4.12)."""
    if team.id not in (match.home_team_id, match.away_team_id):
        raise AppError("TEAM_NOT_IN_MATCH", "Команда не участвует в этом матче")

    rows = await session.execute(
        select(MatchLineup, Player)
        .join(Player, Player.id == MatchLineup.player_id)
        .where(MatchLineup.match_id == match.id, MatchLineup.team_id == team.id)
        .order_by(MatchLineup.shirt_number.asc().nulls_last(), Player.id)
    )
    lineup = [
        MatchLineupPlayer(
            player=PlayerRef.model_validate(player),
            shirt_number=entry.shirt_number,
            is_goalkeeper=entry.is_goalkeeper,
        )
        for entry, player in rows
    ]

    squad = await queries.get_match_team_squad(session, match.id, team.id)
    available = [
        SquadCandidatePlayer(
            membership_id=entry.membership.id,
            player=PlayerRef.model_validate(entry.player),
            shirt_number=entry.membership.shirt_number,
            photo_url=entry.player.photo_url,
        )
        for entry in squad
    ]

    locked = match.protocol_status == ProtocolStatus.CLOSED or (
        match.scheduled_at is not None and datetime.now(UTC) >= match.scheduled_at
    )
    return CaptainLineupOut(
        match_id=match.id,
        team=TeamRef.model_validate(team),
        scheduled_at=match.scheduled_at,
        protocol_status=match.protocol_status,
        locked=locked,
        lineup=lineup,
        available=available,
    )


@router.get("", response_model=Page[MatchListItem], summary="Матчи команды с открытым протоколом")
async def list_matches(
    session: SessionDep, team: CaptainTeam, pagination: PaginationDep
) -> Page[MatchListItem]:
    """Матчи команды с незакрытым протоколом, будущие и прошедшие (ТЗ, 4.3; задача 4.12)."""
    items, total = await queries.list_team_open_matches(
        session, team.id, limit=pagination.limit, offset=pagination.offset
    )
    rows = await queries.collect_match_rows(session, items)
    return Page[MatchListItem](
        items=[to_match_item(row) for row in rows],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/{match_id}/lineup",
    response_model=CaptainLineupOut,
    responses=_ERRORS,
    summary="Состав команды на матч",
)
async def get_lineup(
    match_id: int, session: SessionDep, team: CaptainTeam
) -> CaptainLineupOut:
    """Текущий состав, доступные игроки и признак блокировки (ТЗ, 4.3; задача 4.12)."""
    match = await schedule.get_match(session, match_id)
    return await _lineup_out(session, match, team)


@router.put(
    "/{match_id}/lineup",
    response_model=CaptainLineupOut,
    responses=_ERRORS,
    summary="Выставить состав команды на матч",
)
async def set_lineup(
    match_id: int, payload: LineupUpdate, session: SessionDep, user: CurrentUser, team: CaptainTeam
) -> CaptainLineupOut:
    """Полная замена состава своей команды до начала матча (ТЗ, раздел 8; вопрос 3)."""
    players = [
        (entry.player_id, entry.shirt_number, entry.is_goalkeeper) for entry in payload.players
    ]
    await protocol.set_lineup(
        session, match_id, team.id, players, actor_id=user.id, captain_team_id=team.id
    )
    match = await schedule.get_match(session, match_id)
    result = await _lineup_out(session, match, team)
    await session.commit()
    return result
