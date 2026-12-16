"""Панель админа: аккаунты судей и админов (ТЗ, разделы 4.3, 10; задача 4.2).

Доступ только для роли `admin`. Аккаунты команд (роль `captain`) здесь не создаются и не
правятся — ими занимаются эндпоинты команд (задача 4.4). Пароль генерируется на сервере и
показывается один раз: при создании аккаунта и при сбросе пароля.

Удаление штатного аккаунта (`DELETE /admin/users/{id}`) — задача 3.9 плана исправлений:
нельзя удалить себя и судью, назначенного на матчи.
"""

from fastapi import APIRouter, Query, Response, status

from app.api.deps import AdminUser, PaginationDep, SessionDep
from app.models.enums import UserRole
from app.schemas.common import ErrorResponse, Page
from app.schemas.user import CreatedUserOut, PasswordOut, UserCreate, UserOut, UserUpdate
from app.services import users as users_service

router = APIRouter(prefix="/admin/users", tags=["admin: users"])

_ERRORS = {
    400: {"model": ErrorResponse, "description": "Некорректные данные"},
    404: {"model": ErrorResponse, "description": "Пользователь не найден"},
    409: {"model": ErrorResponse, "description": "Логин уже занят, нельзя удалить себя или судью матчей"},
    422: {"model": ErrorResponse, "description": "Ошибка валидации"},
}


@router.get("", response_model=Page[UserOut], summary="Список аккаунтов судей и админов")
async def list_users(
    session: SessionDep,
    _: AdminUser,
    pagination: PaginationDep,
    role: UserRole | None = Query(default=None, description="Фильтр по роли (admin или referee)"),
    search: str | None = Query(default=None, description="Поиск по логину и ФИО"),
) -> Page[UserOut]:
    """Штатные аккаунты (ТЗ, 4.3): судьи и админы, с фильтром по роли и поиском."""
    users, total = await users_service.list_users(
        session, role=role, search=search, limit=pagination.limit, offset=pagination.offset
    )
    return Page[UserOut](
        items=[UserOut.model_validate(user) for user in users],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.post(
    "",
    response_model=CreatedUserOut,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Создать аккаунт судьи или админа",
)
async def create_user(payload: UserCreate, session: SessionDep, admin: AdminUser) -> CreatedUserOut:
    """Создание аккаунта судьи или админа (ТЗ, 4.3). Пароль показывается один раз в ответе."""
    created = await users_service.create_user(
        session,
        login=payload.login,
        role=payload.role,
        full_name=payload.full_name,
        actor_id=admin.id,
    )
    result = CreatedUserOut(
        **UserOut.model_validate(created.user).model_dump(), password=created.password
    )
    await session.commit()
    return result


@router.patch(
    "/{user_id}",
    response_model=UserOut,
    responses=_ERRORS,
    summary="Правка ФИО и блокировки аккаунта",
)
async def update_user(
    user_id: int, payload: UserUpdate, session: SessionDep, admin: AdminUser
) -> UserOut:
    """Правка ФИО и блокировки (ТЗ, 4.3). `login` и `role` неизменяемы."""
    data = payload.model_dump(exclude_unset=True)
    user = await users_service.update_user(session, user_id, actor_id=admin.id, **data)
    result = UserOut.model_validate(user)
    await session.commit()
    return result


@router.post(
    "/{user_id}/reset-password",
    response_model=PasswordOut,
    responses=_ERRORS,
    summary="Сброс пароля (пароль показывается один раз)",
)
async def reset_password(user_id: int, session: SessionDep, admin: AdminUser) -> PasswordOut:
    """Сброс пароля аккаунта (ТЗ, 4.1, 11): новый пароль показывается один раз, токены отозваны."""
    result = await users_service.reset_user_password(session, user_id, actor_id=admin.id)
    out = PasswordOut(login=result.login, password=result.password)
    await session.commit()
    return out


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
    summary="Удалить штатный аккаунт (не себя и не судью матчей)",
)
async def delete_user(user_id: int, session: SessionDep, admin: AdminUser) -> Response:
    """Удаление аккаунта судьи или админа (задача 3.9).

    Нельзя удалить себя (`CANNOT_DELETE_SELF`) и судью, назначенного на матчи
    (`USER_ASSIGNED_AS_REFEREE`). Записи аудита и заявок сохраняются с `user_id = NULL`.
    """
    await users_service.delete_user(session, user_id, actor_id=admin.id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
