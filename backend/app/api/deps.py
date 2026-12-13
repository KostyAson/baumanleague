from typing import Annotated

from fastapi import Depends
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
