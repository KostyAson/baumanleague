from typing import Annotated

import jwt
from fastapi import Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.errors import AppError, NotFoundError, PermissionDeniedError
from app.core.security import decode_token
from app.models import Team, User
from app.models.enums import UserRole

# Сессия БД на один запрос: все эндпоинты получают её через `SessionDep`.
#
# Соглашение о транзакциях: сервисы делают `flush`, но не `commit`, поэтому эндпоинт, который
# меняет данные, сам вызывает `await session.commit()` после вызова сервиса. Явный commit выбран
# вместо commit в зависимости с `yield`: порядок выхода из таких зависимостей относительно
# отправки ответа менялся между версиями FastAPI, а клиент не должен получить 200 до фиксации
# транзакции (подробнее — README, «Структура backend»).
SessionDep = Annotated[AsyncSession, Depends(get_session)]


class Pagination:
    """Параметры пагинации списков (ТЗ, раздел 10): `limit` (1..100, по умолчанию 20), `offset`.

    Общая зависимость для публичных списков. Ответ списка — схема `Page` (`schemas/common.py`).
    """

    def __init__(
        self,
        limit: int = Query(default=20, ge=1, le=100, description="Размер страницы (1..100)"),
        offset: int = Query(default=0, ge=0, description="Смещение от начала списка"),
    ) -> None:
        self.limit = limit
        self.offset = offset


PaginationDep = Annotated[Pagination, Depends()]

# Bearer-токен в заголовке Authorization. auto_error=False — отсутствие заголовка обрабатываем
# сами, чтобы вернуть ошибку в едином формате (ТЗ, раздел 10).
bearer_scheme = HTTPBearer(auto_error=False)
BearerDep = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


async def get_current_user(session: SessionDep, credentials: BearerDep) -> User:
    """Пользователь по access-токену (ТЗ, 4.1, 11).

    Проверяет подпись и срок (через `decode_token`), существование пользователя, активность
    аккаунта и версию токенов: access-токен тоже сверяет `ver`, поэтому сброс или смена пароля
    сразу отзывают и его. Ошибки — в едином формате (`UNAUTHORIZED`, `ACCOUNT_BLOCKED`,
    `TOKEN_REVOKED`).
    """
    if credentials is None or not credentials.credentials:
        raise AppError("UNAUTHORIZED", "Требуется авторизация", status_code=401)
    try:
        payload = decode_token(credentials.credentials, "access")
    except jwt.InvalidTokenError as exc:
        raise AppError("UNAUTHORIZED", "Недействительный токен", status_code=401) from exc
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AppError("UNAUTHORIZED", "Недействительный токен", status_code=401) from exc
    user = await session.get(User, user_id)
    if user is None:
        raise AppError("UNAUTHORIZED", "Пользователь не найден", status_code=401)
    if not user.is_active:
        raise AppError("ACCOUNT_BLOCKED", "Аккаунт заблокирован", status_code=403)
    if payload.get("ver") != user.token_version:
        raise AppError("TOKEN_REVOKED", "Токен отозван, войдите заново", status_code=401)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(*roles: UserRole):
    """Фабрика зависимости: пускает только пользователей с ролью из списка, иначе 403."""
    allowed = frozenset(roles)

    async def dependency(user: CurrentUser) -> User:
        if user.role not in allowed:
            raise PermissionDeniedError()
        return user

    return dependency


# Текущий пользователь с ролью админа. Используется эндпоинтами `/admin/*` (ТЗ, 4.3).
AdminUser = Annotated[User, Depends(require_role(UserRole.ADMIN))]

# Текущий пользователь с ролью судьи. Используется эндпоинтами `/referee/*` (ТЗ, 4.3; задача 4.11).
RefereeUser = Annotated[User, Depends(require_role(UserRole.REFEREE))]


async def get_captain_team(user: CurrentUser, session: SessionDep) -> Team:
    """Команда аккаунта-капитана (ТЗ, 4.1). Используется эндпоинтами `/captain/*`."""
    if user.role != UserRole.CAPTAIN or user.team_id is None:
        raise PermissionDeniedError("Требуется аккаунт команды")
    team = await session.get(Team, user.team_id)
    if team is None:
        raise NotFoundError("Команда не найдена", code="TEAM_NOT_FOUND")
    return team


CaptainTeam = Annotated[Team, Depends(get_captain_team)]
