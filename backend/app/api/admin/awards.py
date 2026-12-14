"""Панель админа: типы наград и ручные личные награды (ТЗ, раздел 7; задача 4.8).

Доступ только для роли `admin`. Типы наград — справочник; ручные награды `player_award` —
записи админа. Автоматические награды (лучший бомбардир и т.п.) считаются «на лету» и здесь
не хранятся.
"""

from fastapi import APIRouter, Query, Response, status

from app.api.deps import AdminUser, PaginationDep, SessionDep
from app.core.errors import AppError
from app.schemas.award import PlayerAwardCreate, PlayerAwardOut, PlayerAwardUpdate
from app.schemas.catalog import AwardTypeCreate, AwardTypeOut, AwardTypeUpdate
from app.schemas.common import ErrorResponse, Page
from app.services import catalog, history

router = APIRouter(prefix="/admin", tags=["admin: awards"])

_ERRORS = {
    400: {"model": ErrorResponse, "description": "Некорректные данные"},
    404: {"model": ErrorResponse, "description": "Тип награды или награда не найдены"},
    409: {"model": ErrorResponse, "description": "Конфликт (название занято, ссылки)"},
    422: {"model": ErrorResponse, "description": "Ошибка валидации"},
}


@router.get(
    "/award-types", response_model=Page[AwardTypeOut], summary="Список типов наград"
)
async def list_award_types(
    session: SessionDep, _: AdminUser, pagination: PaginationDep
) -> Page[AwardTypeOut]:
    """Типы наград по названию (ТЗ, 7)."""
    items, total = await catalog.list_award_types(
        session, limit=pagination.limit, offset=pagination.offset
    )
    return Page[AwardTypeOut](
        items=[AwardTypeOut.model_validate(item) for item in items],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.post(
    "/award-types",
    response_model=AwardTypeOut,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Создать тип награды",
)
async def create_award_type(
    payload: AwardTypeCreate, session: SessionDep, admin: AdminUser
) -> AwardTypeOut:
    """Создание типа награды; название уникально (ТЗ, 7)."""
    award_type = await catalog.create_award_type(
        session, name=payload.name, actor_id=admin.id
    )
    result = AwardTypeOut.model_validate(award_type)
    await session.commit()
    return result


@router.patch(
    "/award-types/{award_type_id}",
    response_model=AwardTypeOut,
    responses=_ERRORS,
    summary="Переименовать тип награды",
)
async def update_award_type(
    award_type_id: int, payload: AwardTypeUpdate, session: SessionDep, admin: AdminUser
) -> AwardTypeOut:
    """Правка названия типа награды (ТЗ, 7)."""
    award_type = await catalog.update_award_type(
        session, award_type_id, name=payload.name, actor_id=admin.id
    )
    result = AwardTypeOut.model_validate(award_type)
    await session.commit()
    return result


@router.delete(
    "/award-types/{award_type_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
    summary="Удалить тип награды",
)
async def delete_award_type(
    award_type_id: int, session: SessionDep, admin: AdminUser
) -> Response:
    """Удаление неиспользуемого типа награды (иначе `IN_USE`)."""
    await catalog.delete_award_type(session, award_type_id, actor_id=admin.id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/player-awards", response_model=Page[PlayerAwardOut], summary="Список ручных наград"
)
async def list_player_awards(
    session: SessionDep,
    _: AdminUser,
    pagination: PaginationDep,
    season: int | None = Query(default=None, description="Сезон"),
    player: int | None = Query(default=None, description="Игрок"),
    tournament: int | None = Query(default=None, description="Турнир"),
    team: int | None = Query(default=None, description="Команда"),
) -> Page[PlayerAwardOut]:
    """Ручные награды игроков с фильтрами и пагинацией (ТЗ, 7)."""
    items, total = await history.list_player_awards(
        session,
        season_id=season,
        player_id=player,
        tournament_id=tournament,
        team_id=team,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return Page[PlayerAwardOut](
        items=[PlayerAwardOut.model_validate(item) for item in items],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/player-awards/{award_id}",
    response_model=PlayerAwardOut,
    responses=_ERRORS,
    summary="Ручная награда игрока",
)
async def get_player_award(award_id: int, session: SessionDep, _: AdminUser) -> PlayerAwardOut:
    """Ручная награда по id (ТЗ, 7)."""
    award = await history.get_player_award(session, award_id)
    return PlayerAwardOut.model_validate(award)


@router.post(
    "/player-awards",
    response_model=PlayerAwardOut,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Создать ручную награду игрока",
)
async def create_player_award(
    payload: PlayerAwardCreate, session: SessionDep, admin: AdminUser
) -> PlayerAwardOut:
    """Ручная награда: тип, сезон и игрок обязательны (ТЗ, 7)."""
    award = await history.create_player_award(
        session,
        award_type_id=payload.award_type_id,
        season_id=payload.season_id,
        player_id=payload.player_id,
        tournament_id=payload.tournament_id,
        team_id=payload.team_id,
        actor_id=admin.id,
    )
    result = PlayerAwardOut.model_validate(award)
    await session.commit()
    return result


@router.patch(
    "/player-awards/{award_id}",
    response_model=PlayerAwardOut,
    responses=_ERRORS,
    summary="Правка ручной награды игрока",
)
async def update_player_award(
    award_id: int, payload: PlayerAwardUpdate, session: SessionDep, admin: AdminUser
) -> PlayerAwardOut:
    """Правка награды; турнир и команду можно снять (`null`) (ТЗ, 7)."""
    data = payload.model_dump(exclude_unset=True)
    for field in ("award_type_id", "season_id", "player_id"):
        if field in data and data[field] is None:
            raise AppError("VALIDATION_ERROR", "Обязательное поле награды не может быть пустым")
    award = await history.update_player_award(
        session, award_id, actor_id=admin.id, **data
    )
    result = PlayerAwardOut.model_validate(award)
    await session.commit()
    return result


@router.delete(
    "/player-awards/{award_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
    summary="Удалить ручную награду игрока",
)
async def delete_player_award(
    award_id: int, session: SessionDep, admin: AdminUser
) -> Response:
    """Удаление ручной награды (ТЗ, 7)."""
    await history.delete_player_award(session, award_id, actor_id=admin.id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

