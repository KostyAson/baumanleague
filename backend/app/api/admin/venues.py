"""Панель админа: площадки (ТЗ, разделы 3.7, 10; задача 4.3).

Доступ только для роли `admin`. CRUD площадок; удаление запрещено, пока площадка используется
в матчах (`IN_USE`).
"""

from fastapi import APIRouter, Response, status

from app.api.deps import AdminUser, PaginationDep, SessionDep
from app.schemas.catalog import VenueCreate, VenueOut, VenueUpdate
from app.schemas.common import ErrorResponse, Page
from app.services import catalog

router = APIRouter(prefix="/admin/venues", tags=["admin: venues"])

_ERRORS = {
    404: {"model": ErrorResponse, "description": "Площадка не найдена"},
    409: {"model": ErrorResponse, "description": "Конфликт"},
    422: {"model": ErrorResponse, "description": "Ошибка валидации"},
}


@router.get("", response_model=Page[VenueOut], summary="Список площадок")
async def list_venues(
    session: SessionDep, _: AdminUser, pagination: PaginationDep
) -> Page[VenueOut]:
    """Площадки по названию (ТЗ, 3.7)."""
    items, total = await catalog.list_venues(
        session, limit=pagination.limit, offset=pagination.offset
    )
    return Page[VenueOut](
        items=[VenueOut.model_validate(venue) for venue in items],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.post(
    "",
    response_model=VenueOut,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Создать площадку",
)
async def create_venue(payload: VenueCreate, session: SessionDep, admin: AdminUser) -> VenueOut:
    """Создание площадки (ТЗ, 3.7)."""
    venue = await catalog.create_venue(
        session, name=payload.name, address=payload.address, actor_id=admin.id
    )
    result = VenueOut.model_validate(venue)
    await session.commit()
    return result


@router.patch(
    "/{venue_id}",
    response_model=VenueOut,
    responses=_ERRORS,
    summary="Правка площадки",
)
async def update_venue(
    venue_id: int, payload: VenueUpdate, session: SessionDep, admin: AdminUser
) -> VenueOut:
    """Правка названия и адреса площадки (ТЗ, 3.7)."""
    data = payload.model_dump(exclude_unset=True)
    venue = await catalog.update_venue(session, venue_id, actor_id=admin.id, **data)
    result = VenueOut.model_validate(venue)
    await session.commit()
    return result


@router.delete(
    "/{venue_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
    summary="Удалить площадку",
)
async def delete_venue(venue_id: int, session: SessionDep, admin: AdminUser) -> Response:
    """Удаление площадки (ТЗ, 3.7). Занятую матчами площадку удалить нельзя (`IN_USE`)."""
    await catalog.delete_venue(session, venue_id, actor_id=admin.id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
