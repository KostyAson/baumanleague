from typing import Annotated

from fastapi import Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session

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
