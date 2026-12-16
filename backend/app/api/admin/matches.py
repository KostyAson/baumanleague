"""Панель админа: матчи, судьи и протокол (ТЗ, разделы 3.4, 3.6, 3.7, 8, 10; задачи 4.7, 4.8).

Доступ только для роли `admin`. Админ пользуется теми же операциями протокола, что и судья
(задача 4.11), но без проверки назначения на матч. Отдельные `/referee/matches/*` появятся в 4.11.

Список матчей с фильтрами публичного списка плюс `protocol_status` и судья, карточка матча и
удаление пустого запланированного матча (`GET /admin/matches`, `GET /admin/matches/{id}`,
`DELETE /admin/matches/{id}`) — задачи 3.4, 3.8 плана исправлений.
"""

from datetime import date

from fastapi import APIRouter, Query, Response, status
from sqlalchemy import select

from app.api.deps import AdminUser, PaginationDep, SessionDep
from app.api.public.matches import to_match_detail, to_match_item
from app.models import MatchReferee, User
from app.models.enums import MatchStatus, ProtocolStatus
from app.schemas.common import ErrorResponse, Page
from app.schemas.match import (
    BracketSlotUpdate,
    EventsUpdate,
    LineupUpdate,
    MatchAdminDetail,
    MatchAdminListItem,
    MatchAdminOut,
    MatchCreate,
    MatchUpdate,
    PostponeRequest,
    RefereeOut,
    RefereesOut,
    RefereesUpdate,
    ResultUpdate,
    TechnicalResultUpdate,
)
from app.services import bracket, protocol, queries, schedule

router = APIRouter(prefix="/admin/matches", tags=["admin: matches"])

_ERRORS = {
    400: {"model": ErrorResponse, "description": "Некорректные данные"},
    404: {"model": ErrorResponse, "description": "Матч, команда или пользователь не найдены"},
    409: {"model": ErrorResponse, "description": "Конфликт (закрытый протокол, сетка, счёт)"},
    422: {"model": ErrorResponse, "description": "Ошибка валидации"},
}


async def _match_out(session: SessionDep, match_id: int) -> MatchAdminOut:
    return MatchAdminOut.model_validate(await schedule.get_match(session, match_id))


@router.get("", response_model=Page[MatchAdminListItem], summary="Список матчей")
async def list_matches(
    session: SessionDep,
    _: AdminUser,
    pagination: PaginationDep,
    season: int | None = Query(default=None, description="Сезон"),
    tournament: int | None = Query(default=None, description="Турнир"),
    round: int | None = Query(default=None, ge=1, description="Тур лиги или раунд кубка"),
    team: int | None = Query(default=None, description="Команда (хозяева или гости)"),
    date_from: date | None = Query(default=None, description="Дата матча от (по часовому поясу лиги)"),
    date_to: date | None = Query(default=None, description="Дата матча до (по часовому поясу лиги)"),
    status: MatchStatus | None = Query(default=None, description="Статус матча"),
    protocol_status: ProtocolStatus | None = Query(
        default=None, description="Статус протокола"
    ),
    referee: int | None = Query(default=None, description="Назначенный судья (user_id)"),
    referee_name: str | None = Query(default=None, description="Поиск по имени судьи архива"),
) -> Page[MatchAdminListItem]:
    """Матчи с фильтрами публичного списка плюс `protocol_status` и судья (задача 3.4)."""
    items, total = await queries.list_matches(
        session,
        season_id=season,
        tournament_id=tournament,
        round_number=round,
        team_id=team,
        date_from=date_from,
        date_to=date_to,
        status=status,
        protocol_status=protocol_status,
        referee_id=referee,
        referee=referee_name,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    rows = await queries.list_admin_match_rows(session, items)
    return Page[MatchAdminListItem](
        items=[
            MatchAdminListItem(
                **to_match_item(row.match_row).model_dump(),
                protocol_status=row.protocol_status,
                referee_name=row.match_row.match.referee_name,
                referee=RefereeOut(id=row.referee.id, full_name=row.referee.full_name)
                if row.referee
                else None,
            )
            for row in rows
        ],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/{match_id}",
    response_model=MatchAdminDetail,
    responses=_ERRORS,
    summary="Карточка матча: судьи, составы, события",
)
async def get_match_detail(match_id: int, session: SessionDep, _: AdminUser) -> MatchAdminDetail:
    """Матч, судьи, составы и события для панели админа (задача 3.4)."""
    detail = await queries.get_match_detail(session, match_id)
    base = to_match_detail(detail)
    return MatchAdminDetail(
        **MatchAdminOut.model_validate(detail.match).model_dump(),
        tournament=base.tournament,
        home_team=base.home_team,
        away_team=base.away_team,
        venue=base.venue,
        mvp=base.mvp,
        referees=base.referees,
        lineups=base.lineups,
        events=base.events,
    )


@router.delete(
    "/{match_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
    summary="Удалить пустой запланированный матч",
)
async def delete_match(match_id: int, session: SessionDep, admin: AdminUser) -> Response:
    """Удаление матча с открытым протоколом вне завершённого турнира (задача 3.8).

    Для матчей сетки кубка — только пока не начался первый раунд (`BRACKET_LOCKED`).
    """
    await schedule.delete_match(session, match_id, actor_id=admin.id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "",
    response_model=MatchAdminOut,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Создать матч вручную",
)
async def create_match(
    payload: MatchCreate, session: SessionDep, admin: AdminUser
) -> MatchAdminOut:
    """Ручное создание матча: турнир и тур обязательны (ТЗ, 3.7)."""
    match = await schedule.create_match(
        session,
        tournament_id=payload.tournament_id,
        round=payload.round,
        home_team_id=payload.home_team_id,
        away_team_id=payload.away_team_id,
        scheduled_at=payload.scheduled_at,
        venue_id=payload.venue_id,
        external_id=payload.external_id,
        actor_id=admin.id,
    )
    result = MatchAdminOut.model_validate(match)
    await session.commit()
    return result


@router.patch(
    "/{match_id}",
    response_model=MatchAdminOut,
    responses=_ERRORS,
    summary="Правка матча: дата, площадка, тур",
)
async def update_match(
    match_id: int, payload: MatchUpdate, session: SessionDep, admin: AdminUser
) -> MatchAdminOut:
    """Правка даты, площадки и тура; закрытый протокол менять нельзя (ТЗ, 3.7)."""
    data = payload.model_dump(exclude_unset=True)
    match = await schedule.update_match(session, match_id, actor_id=admin.id, **data)
    result = MatchAdminOut.model_validate(match)
    await session.commit()
    return result


@router.post(
    "/{match_id}/postpone",
    response_model=MatchAdminOut,
    responses=_ERRORS,
    summary="Перенести матч",
)
async def postpone_match(
    match_id: int,
    session: SessionDep,
    admin: AdminUser,
    payload: PostponeRequest | None = None,
) -> MatchAdminOut:
    """Статус `postponed`, при указании — новая дата (ТЗ, 3.7)."""
    match = await schedule.postpone_match(
        session,
        match_id,
        payload.scheduled_at if payload else None,
        actor_id=admin.id,
    )
    result = MatchAdminOut.model_validate(match)
    await session.commit()
    return result


@router.post(
    "/{match_id}/cancel",
    response_model=MatchAdminOut,
    responses=_ERRORS,
    summary="Отменить матч",
)
async def cancel_match(match_id: int, session: SessionDep, admin: AdminUser) -> MatchAdminOut:
    """Статус `cancelled` (ТЗ, 3.7)."""
    match = await schedule.cancel_match(session, match_id, actor_id=admin.id)
    result = MatchAdminOut.model_validate(match)
    await session.commit()
    return result


@router.put(
    "/{match_id}/bracket-slot",
    response_model=MatchAdminOut,
    responses=_ERRORS,
    summary="Изменить пару в сетке кубка",
)
async def update_bracket_slot(
    match_id: int, payload: BracketSlotUpdate, session: SessionDep, admin: AdminUser
) -> MatchAdminOut:
    """Ручная правка пары до начала первого раунда (ТЗ, 3.4)."""
    match = await bracket.update_bracket_slot(
        session,
        match_id,
        payload.home_team_id,
        payload.away_team_id,
        actor_id=admin.id,
    )
    result = MatchAdminOut.model_validate(match)
    await session.commit()
    return result


@router.put(
    "/{match_id}/referees",
    response_model=RefereesOut,
    responses=_ERRORS,
    summary="Назначить судей на матч (полная замена списка)",
)
async def set_referees(
    match_id: int, payload: RefereesUpdate, session: SessionDep, admin: AdminUser
) -> RefereesOut:
    """Полная замена списка судей: недостающих назначает, лишних снимает (ТЗ, 4.3)."""
    match = await schedule.get_match(session, match_id)
    existing = set(
        await session.scalars(
            select(MatchReferee.user_id).where(MatchReferee.match_id == match.id)
        )
    )
    desired = list(dict.fromkeys(payload.referee_ids))
    desired_set = set(desired)
    for user_id in existing - desired_set:
        await protocol.unassign_referee(session, match.id, user_id, actor_id=admin.id)
    for user_id in desired:
        if user_id not in existing:
            await protocol.assign_referee(session, match.id, user_id, actor_id=admin.id)

    rows = await session.execute(
        select(MatchReferee.user_id, User.full_name)
        .join(User, User.id == MatchReferee.user_id)
        .where(MatchReferee.match_id == match.id)
        .order_by(MatchReferee.user_id)
    )
    result = RefereesOut(
        match_id=match.id,
        referees=[RefereeOut(id=user_id, full_name=full_name) for user_id, full_name in rows],
    )
    await session.commit()
    return result


@router.post(
    "/{match_id}/reopen",
    response_model=MatchAdminOut,
    responses=_ERRORS,
    summary="Повторно открыть закрытый протокол",
)
async def reopen_protocol(match_id: int, session: SessionDep, admin: AdminUser) -> MatchAdminOut:
    """Повторное открытие протокола только админом (ТЗ, раздел 8, задача 2.7)."""
    match = await protocol.reopen_protocol(session, match_id, actor_id=admin.id)
    result = MatchAdminOut.model_validate(match)
    await session.commit()
    return result


@router.put(
    "/{match_id}/lineups/{team_id}",
    response_model=MatchAdminOut,
    responses=_ERRORS,
    summary="Полностью заменить состав команды на матч",
)
async def set_lineup(
    match_id: int,
    team_id: int,
    payload: LineupUpdate,
    session: SessionDep,
    admin: AdminUser,
) -> MatchAdminOut:
    """Состав с одним вратарём; админ меняет составы до закрытия протокола (ТЗ, раздел 8)."""
    players = [
        (entry.player_id, entry.shirt_number, entry.is_goalkeeper)
        for entry in payload.players
    ]
    await protocol.set_lineup(session, match_id, team_id, players, actor_id=admin.id)
    result = await _match_out(session, match_id)
    await session.commit()
    return result


@router.put(
    "/{match_id}/events",
    response_model=MatchAdminOut,
    responses=_ERRORS,
    summary="Полностью заменить события матча",
)
async def set_events(
    match_id: int, payload: EventsUpdate, session: SessionDep, admin: AdminUser
) -> MatchAdminOut:
    """Голы, автоголы и карточки с ассистентом и минутой (ТЗ, раздел 8)."""
    events = [
        protocol.EventInput(
            type=entry.type,
            player_id=entry.player_id,
            assist_player_id=entry.assist_player_id,
            minute=entry.minute,
        )
        for entry in payload.events
    ]
    await protocol.set_events(session, match_id, events, actor_id=admin.id)
    result = await _match_out(session, match_id)
    await session.commit()
    return result


@router.put(
    "/{match_id}/result",
    response_model=MatchAdminOut,
    responses=_ERRORS,
    summary="Указать счёт, пенальти и MVP",
)
async def set_result(
    match_id: int, payload: ResultUpdate, session: SessionDep, admin: AdminUser
) -> MatchAdminOut:
    """Счёт, серия пенальти и MVP; снимает технический результат (ТЗ, раздел 8)."""
    match = await protocol.set_result(
        session,
        match_id,
        home_score=payload.home_score,
        away_score=payload.away_score,
        home_penalties=payload.home_penalties,
        away_penalties=payload.away_penalties,
        mvp_player_id=payload.mvp_player_id,
        actor_id=admin.id,
    )
    result = MatchAdminOut.model_validate(match)
    await session.commit()
    return result


@router.put(
    "/{match_id}/technical-result",
    response_model=MatchAdminOut,
    responses=_ERRORS,
    summary="Указать или снять технический результат",
)
async def set_technical_result(
    match_id: int,
    payload: TechnicalResultUpdate,
    session: SessionDep,
    admin: AdminUser,
) -> MatchAdminOut:
    """Технический результат 5:0 или поражение обеим; `null` снимает его (ТЗ, 3.6)."""
    match = await protocol.set_technical_result(
        session, match_id, payload.technical_result, actor_id=admin.id
    )
    result = MatchAdminOut.model_validate(match)
    await session.commit()
    return result


@router.post(
    "/{match_id}/close",
    response_model=MatchAdminOut,
    responses=_ERRORS,
    summary="Закрыть протокол матча",
)
async def close_protocol(match_id: int, session: SessionDep, admin: AdminUser) -> MatchAdminOut:
    """Проверки раздела 8 и фиксация результата; админу назначение судьи не нужно."""
    match = await protocol.close_protocol(session, match_id, actor_id=admin.id)
    result = MatchAdminOut.model_validate(match)
    await session.commit()
    return result

