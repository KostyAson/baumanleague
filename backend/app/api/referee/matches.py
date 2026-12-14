"""Панель судьи: протокол назначенного матча (ТЗ, раздел 4.3, раздел 8; задача 4.11).

Доступ только для роли `referee` (зависимость `RefereeUser`). Судья видит и правит только те
матчи, на которые назначен (`ensure_referee_assigned`, иначе 403 `NOT_ASSIGNED_REFEREE`). Логика
протокола — общая с админской (`services/protocol.py`).
"""

from fastapi import APIRouter

from app.api.deps import PaginationDep, RefereeUser, SessionDep
from app.api.public.matches import to_match_detail, to_match_item
from app.schemas.common import ErrorResponse, Page
from app.schemas.match import (
    EventsUpdate,
    LineupUpdate,
    MatchListItem,
    RefereeMatchDetail,
    ResultUpdate,
    SquadCandidatePlayer,
    TeamSquadCandidates,
    TechnicalResultUpdate,
)
from app.schemas.season import PlayerRef, TeamRef
from app.services import protocol, queries, schedule

router = APIRouter(prefix="/referee/matches", tags=["referee: matches"])

_ERRORS = {
    400: {"model": ErrorResponse, "description": "Некорректные данные или счёт"},
    403: {"model": ErrorResponse, "description": "Судья не назначен на матч"},
    404: {"model": ErrorResponse, "description": "Матч или игрок не найдены"},
    409: {"model": ErrorResponse, "description": "Конфликт (закрытый протокол)"},
    422: {"model": ErrorResponse, "description": "Ошибка валидации"},
}


async def _detail_out(session: SessionDep, match_id: int) -> RefereeMatchDetail:
    """Протокол матча с заявками обеих команд на дату матча (ТЗ, раздел 8; задача 4.11)."""
    detail = await queries.get_match_detail(session, match_id)
    base = to_match_detail(detail)

    squads: list[TeamSquadCandidates] = []
    for team in (detail.home_team, detail.away_team):
        if team is None:
            continue
        entries = await queries.get_match_team_squad(session, match_id, team.id)
        squads.append(
            TeamSquadCandidates(
                team=TeamRef.model_validate(team),
                players=[
                    SquadCandidatePlayer(
                        membership_id=entry.membership.id,
                        player=PlayerRef.model_validate(entry.player),
                        shirt_number=entry.membership.shirt_number,
                        photo_url=entry.player.photo_url,
                    )
                    for entry in entries
                ],
            )
        )
    return RefereeMatchDetail(**base.model_dump(), squads=squads)


@router.get("", response_model=Page[MatchListItem], summary="Назначенные матчи")
async def list_matches(
    session: SessionDep, referee: RefereeUser, pagination: PaginationDep
) -> Page[MatchListItem]:
    """Матчи, назначенные судье (ТЗ, 4.3; задача 4.11)."""
    items, total = await queries.list_referee_matches(
        session, referee.id, limit=pagination.limit, offset=pagination.offset
    )
    rows = await queries.collect_match_rows(session, items)
    return Page[MatchListItem](
        items=[to_match_item(row) for row in rows],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/{match_id}",
    response_model=RefereeMatchDetail,
    responses=_ERRORS,
    summary="Протокол матча с заявками обеих команд",
)
async def get_match(
    match_id: int, session: SessionDep, referee: RefereeUser
) -> RefereeMatchDetail:
    """Протокол назначенного матча: составы, события, счёт, MVP и заявки команд (ТЗ, раздел 8)."""
    await protocol.ensure_referee_assigned(session, match_id, referee.id)
    return await _detail_out(session, match_id)


@router.put(
    "/{match_id}/lineups/{team_id}",
    response_model=RefereeMatchDetail,
    responses=_ERRORS,
    summary="Полностью заменить состав команды на матч",
)
async def set_lineup(
    match_id: int,
    team_id: int,
    payload: LineupUpdate,
    session: SessionDep,
    referee: RefereeUser,
) -> RefereeMatchDetail:
    """Состав с одним вратарём; судья меняет составы обеих команд (ТЗ, раздел 8)."""
    await protocol.ensure_referee_assigned(session, match_id, referee.id)
    players = [
        (entry.player_id, entry.shirt_number, entry.is_goalkeeper) for entry in payload.players
    ]
    await protocol.set_lineup(session, match_id, team_id, players, actor_id=referee.id)
    result = await _detail_out(session, match_id)
    await session.commit()
    return result


@router.put(
    "/{match_id}/events",
    response_model=RefereeMatchDetail,
    responses=_ERRORS,
    summary="Полностью заменить события матча",
)
async def set_events(
    match_id: int, payload: EventsUpdate, session: SessionDep, referee: RefereeUser
) -> RefereeMatchDetail:
    """Голы, автоголы и карточки с ассистентом и минутой (ТЗ, раздел 8)."""
    await protocol.ensure_referee_assigned(session, match_id, referee.id)
    events = [
        protocol.EventInput(
            type=entry.type,
            player_id=entry.player_id,
            assist_player_id=entry.assist_player_id,
            minute=entry.minute,
        )
        for entry in payload.events
    ]
    await protocol.set_events(session, match_id, events, actor_id=referee.id)
    result = await _detail_out(session, match_id)
    await session.commit()
    return result


@router.put(
    "/{match_id}/result",
    response_model=RefereeMatchDetail,
    responses=_ERRORS,
    summary="Указать счёт, пенальти и MVP",
)
async def set_result(
    match_id: int, payload: ResultUpdate, session: SessionDep, referee: RefereeUser
) -> RefereeMatchDetail:
    """Счёт, серия пенальти и MVP; снимает технический результат (ТЗ, раздел 8)."""
    await protocol.ensure_referee_assigned(session, match_id, referee.id)
    await protocol.set_result(
        session,
        match_id,
        home_score=payload.home_score,
        away_score=payload.away_score,
        home_penalties=payload.home_penalties,
        away_penalties=payload.away_penalties,
        mvp_player_id=payload.mvp_player_id,
        actor_id=referee.id,
    )
    result = await _detail_out(session, match_id)
    await session.commit()
    return result


@router.put(
    "/{match_id}/technical-result",
    response_model=RefereeMatchDetail,
    responses=_ERRORS,
    summary="Указать или снять технический результат",
)
async def set_technical_result(
    match_id: int,
    payload: TechnicalResultUpdate,
    session: SessionDep,
    referee: RefereeUser,
) -> RefereeMatchDetail:
    """Технический результат 5:0 или поражение обеим; `null` снимает его (ТЗ, 3.6)."""
    await protocol.ensure_referee_assigned(session, match_id, referee.id)
    await protocol.set_technical_result(
        session, match_id, payload.technical_result, actor_id=referee.id
    )
    result = await _detail_out(session, match_id)
    await session.commit()
    return result


@router.post(
    "/{match_id}/close",
    response_model=RefereeMatchDetail,
    responses=_ERRORS,
    summary="Закрыть протокол матча",
)
async def close_protocol(
    match_id: int, session: SessionDep, referee: RefereeUser
) -> RefereeMatchDetail:
    """Проверки раздела 8 и фиксация результата (ТЗ, раздел 8)."""
    await protocol.ensure_referee_assigned(session, match_id, referee.id)
    await protocol.close_protocol(session, match_id, actor_id=referee.id)
    result = await _detail_out(session, match_id)
    await session.commit()
    return result
