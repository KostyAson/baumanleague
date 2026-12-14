"""Панель админа: сезоны и трансферные окна (ТЗ, разделы 3.1, 6.2, 6.7, 10; задача 4.3).

Доступ только для роли `admin`. CRUD сезонов и окон и операция «Открыть сезон» (перенос активных
составов прошлого сезона в новый).
"""

from fastapi import APIRouter, Response, status

from app.api.deps import AdminUser, PaginationDep, SessionDep
from app.schemas.common import ErrorResponse, Page
from app.schemas.season import (
    SeasonCreate,
    SeasonListItem,
    SeasonOpenedOut,
    SeasonUpdate,
    TransferWindowCreate,
    TransferWindowOut,
    TransferWindowUpdate,
)
from app.services import queries
from app.services import seasons as seasons_service

router = APIRouter(prefix="/admin", tags=["admin: seasons"])

_ERRORS = {
    400: {"model": ErrorResponse, "description": "Некорректные данные"},
    404: {"model": ErrorResponse, "description": "Объект не найден"},
    409: {"model": ErrorResponse, "description": "Конфликт"},
    422: {"model": ErrorResponse, "description": "Ошибка валидации"},
}
_NOT_FOUND = {404: {"model": ErrorResponse, "description": "Объект не найден"}}


@router.get("/seasons", response_model=Page[SeasonListItem], summary="Список сезонов")
async def list_seasons(
    session: SessionDep, _: AdminUser, pagination: PaginationDep
) -> Page[SeasonListItem]:
    """Список сезонов от новых к старым (ТЗ, 3.1)."""
    items, total = await queries.list_seasons(
        session, limit=pagination.limit, offset=pagination.offset
    )
    return Page[SeasonListItem](
        items=[SeasonListItem.model_validate(season) for season in items],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.post(
    "/seasons",
    response_model=SeasonListItem,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Создать сезон",
)
async def create_season(
    payload: SeasonCreate, session: SessionDep, admin: AdminUser
) -> SeasonListItem:
    """Создание сезона (ТЗ, 3.1). Имя по умолчанию — «Весна 2026» / «Осень 2026»."""
    season = await seasons_service.create_season(
        session,
        year=payload.year,
        half=payload.half,
        start_date=payload.start_date,
        end_date=payload.end_date,
        name=payload.name,
        actor_id=admin.id,
    )
    result = SeasonListItem.model_validate(season)
    await session.commit()
    return result


@router.patch(
    "/seasons/{season_id}",
    response_model=SeasonListItem,
    responses=_ERRORS,
    summary="Правка сезона",
)
async def update_season(
    season_id: int, payload: SeasonUpdate, session: SessionDep, admin: AdminUser
) -> SeasonListItem:
    """Правка сезона: год, половина, имя и даты (ТЗ, 3.1)."""
    data = payload.model_dump(exclude_unset=True)
    season = await seasons_service.update_season(session, season_id, actor_id=admin.id, **data)
    result = SeasonListItem.model_validate(season)
    await session.commit()
    return result


@router.delete(
    "/seasons/{season_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
    summary="Удалить пустой сезон",
)
async def delete_season(season_id: int, session: SessionDep, admin: AdminUser) -> Response:
    """Удаление сезона (ТЗ, 3.1). Непустой сезон удалить нельзя (`SEASON_NOT_EMPTY`)."""
    await seasons_service.delete_season(session, season_id, actor_id=admin.id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/seasons/{season_id}/open",
    response_model=SeasonOpenedOut,
    responses=_ERRORS,
    summary="Открыть сезон (перенести составы)",
)
async def open_season(season_id: int, session: SessionDep, admin: AdminUser) -> SeasonOpenedOut:
    """«Открыть сезон»: делает сезон текущим и переносит активные составы прошлого (ТЗ, 6.7)."""
    season, carried = await seasons_service.open_season(session, season_id, actor_id=admin.id)
    result = SeasonOpenedOut(season=SeasonListItem.model_validate(season), carried_over=carried)
    await session.commit()
    return result


@router.get(
    "/seasons/{season_id}/windows",
    response_model=list[TransferWindowOut],
    responses=_NOT_FOUND,
    summary="Трансферные окна сезона",
)
async def list_transfer_windows(
    season_id: int, session: SessionDep, _: AdminUser
) -> list[TransferWindowOut]:
    """Трансферные окна сезона (ТЗ, 3.1, 6.2) по дате начала."""
    windows = await seasons_service.list_transfer_windows(session, season_id)
    return [TransferWindowOut.model_validate(window) for window in windows]


@router.post(
    "/seasons/{season_id}/windows",
    response_model=TransferWindowOut,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Создать трансферное окно",
)
async def create_transfer_window(
    season_id: int, payload: TransferWindowCreate, session: SessionDep, admin: AdminUser
) -> TransferWindowOut:
    """Создание трансферного окна (ТЗ, 6.2): внутри дат сезона, окна не пересекаются."""
    window = await seasons_service.create_transfer_window(
        session,
        season_id,
        starts_on=payload.starts_on,
        ends_on=payload.ends_on,
        actor_id=admin.id,
    )
    result = TransferWindowOut.model_validate(window)
    await session.commit()
    return result


@router.patch(
    "/windows/{window_id}",
    response_model=TransferWindowOut,
    responses=_ERRORS,
    summary="Правка трансферного окна",
)
async def update_transfer_window(
    window_id: int, payload: TransferWindowUpdate, session: SessionDep, admin: AdminUser
) -> TransferWindowOut:
    """Правка дат трансферного окна (ТЗ, 6.2)."""
    data = payload.model_dump(exclude_unset=True)
    window = await seasons_service.update_transfer_window(
        session, window_id, actor_id=admin.id, **data
    )
    result = TransferWindowOut.model_validate(window)
    await session.commit()
    return result


@router.delete(
    "/windows/{window_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_NOT_FOUND,
    summary="Удалить трансферное окно",
)
async def delete_transfer_window(window_id: int, session: SessionDep, admin: AdminUser) -> Response:
    """Удаление трансферного окна (ТЗ, 6.2)."""
    await seasons_service.delete_transfer_window(session, window_id, actor_id=admin.id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
