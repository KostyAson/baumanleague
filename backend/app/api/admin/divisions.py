"""Панель админа: дивизионы (ТЗ, разделы 3.3, 10; задача 4.3).

Доступ только для роли `admin`. CRUD дивизионов; удаление запрещено, пока дивизион используется
в турнирах (`IN_USE`).
"""

from fastapi import APIRouter, Response, status

from app.api.deps import AdminUser, PaginationDep, SessionDep
from app.schemas.catalog import DivisionCreate, DivisionOut, DivisionUpdate
from app.schemas.common import ErrorResponse, Page
from app.services import catalog

router = APIRouter(prefix="/admin/divisions", tags=["admin: divisions"])

_ERRORS = {
    400: {"model": ErrorResponse, "description": "Некорректные данные"},
    404: {"model": ErrorResponse, "description": "Дивизион не найден"},
    409: {"model": ErrorResponse, "description": "Конфликт"},
    422: {"model": ErrorResponse, "description": "Ошибка валидации"},
}


@router.get("", response_model=Page[DivisionOut], summary="Список дивизионов")
async def list_divisions(
    session: SessionDep, _: AdminUser, pagination: PaginationDep
) -> Page[DivisionOut]:
    """Дивизионы по уровню (ТЗ, 3.3)."""
    items, total = await catalog.list_divisions(
        session, limit=pagination.limit, offset=pagination.offset
    )
    return Page[DivisionOut](
        items=[DivisionOut.model_validate(division) for division in items],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.post(
    "",
    response_model=DivisionOut,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Создать дивизион",
)
async def create_division(
    payload: DivisionCreate, session: SessionDep, admin: AdminUser
) -> DivisionOut:
    """Создание дивизиона (ТЗ, 3.3). Уровень уникален и не меньше 1."""
    division = await catalog.create_division(
        session, name=payload.name, level=payload.level, actor_id=admin.id
    )
    result = DivisionOut.model_validate(division)
    await session.commit()
    return result


@router.patch(
    "/{division_id}",
    response_model=DivisionOut,
    responses=_ERRORS,
    summary="Правка дивизиона",
)
async def update_division(
    division_id: int, payload: DivisionUpdate, session: SessionDep, admin: AdminUser
) -> DivisionOut:
    """Правка названия и уровня дивизиона (ТЗ, 3.3)."""
    data = payload.model_dump(exclude_unset=True)
    division = await catalog.update_division(session, division_id, actor_id=admin.id, **data)
    result = DivisionOut.model_validate(division)
    await session.commit()
    return result


@router.delete(
    "/{division_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
    summary="Удалить дивизион",
)
async def delete_division(division_id: int, session: SessionDep, admin: AdminUser) -> Response:
    """Удаление дивизиона (ТЗ, 3.3). Занятый турнирами дивизион удалить нельзя (`IN_USE`)."""
    await catalog.delete_division(session, division_id, actor_id=admin.id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
