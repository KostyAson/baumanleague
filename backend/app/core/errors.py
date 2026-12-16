from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

# 422 Unprocessable Entity (ТЗ, раздел 10). status.HTTP_422_UNPROCESSABLE_ENTITY объявлена
# устаревшей в новых версиях Starlette, а HTTP_422_UNPROCESSABLE_CONTENT есть только в них,
# поэтому используем числовой код — так модуль работает на любой поддерживаемой версии.
HTTP_422_UNPROCESSABLE_ENTITY = 422


class AppError(Exception):
    """Ошибка бизнес-логики. Формат ответа: {"detail": {"code": ..., "message": ...}} (ТЗ, раздел 10)."""

    status_code: int = status.HTTP_400_BAD_REQUEST

    def __init__(self, code: str, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        if status_code is not None:
            self.status_code = status_code


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND

    def __init__(self, message: str = "Объект не найден", code: str = "NOT_FOUND") -> None:
        super().__init__(code, message)


class PermissionDeniedError(AppError):
    status_code = status.HTTP_403_FORBIDDEN

    def __init__(self, message: str = "Недостаточно прав", code: str = "FORBIDDEN") -> None:
        super().__init__(code, message)


class ConflictError(AppError):
    status_code = status.HTTP_409_CONFLICT


# Коды ошибок по HTTP-статусу (ТЗ, раздел 10). Для остальных статусов — HTTP_<код>.
_HTTP_ERROR_CODES: dict[int, str] = {
    status.HTTP_401_UNAUTHORIZED: "UNAUTHORIZED",
    status.HTTP_403_FORBIDDEN: "FORBIDDEN",
    status.HTTP_404_NOT_FOUND: "NOT_FOUND",
    status.HTTP_405_METHOD_NOT_ALLOWED: "METHOD_NOT_ALLOWED",
}

# Имена ограничений БД -> коды ТЗ (раздел 10). Это страховка на случай гонок: сервисы проверяют
# те же условия заранее и бросают AppError, сюда запрос доходит, только если проверка не успела.
_INTEGRITY_ERRORS: dict[str, tuple[str, str]] = {
    "uq_squad_application_one_unresolved_per_player": (
        "PLAYER_HAS_PENDING_APPLICATION",
        "По игроку уже есть заявка на рассмотрении",
    ),
    "uq_squad_application_new_player_pending": (
        "PLAYER_HAS_PENDING_APPLICATION",
        "По такому игроку уже есть нерассмотренная заявка на добавление",
    ),
    "uq_team_captain_player_id": (
        "PLAYER_ALREADY_CAPTAIN",
        "Игрок уже является капитаном другой команды",
    ),
    "ex_squad_membership_player_period": (
        "PLAYER_NOT_FREE_AGENT",
        "Игрок уже состоит в другой команде",
    ),
}

# Первые элементы loc в ошибках валидации описывают часть запроса, а не поле данных.
_VALIDATION_LOCATIONS = frozenset({"body", "query", "path", "header", "cookie"})


def _content(code: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"detail": {"code": code, "message": message, **extra}}


async def _app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content=_content(exc.code, exc.message))


async def _validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    fields = []
    for error in exc.errors():
        location = [str(part) for part in error.get("loc", ())]
        if location and location[0] in _VALIDATION_LOCATIONS:
            location = location[1:]
        fields.append({"field": ".".join(location), "message": error.get("msg", "")})
    return JSONResponse(
        status_code=HTTP_422_UNPROCESSABLE_ENTITY,
        content=_content("VALIDATION_ERROR", "Некорректные данные запроса", fields=fields),
    )


async def _http_exception_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = _HTTP_ERROR_CODES.get(exc.status_code, f"HTTP_{exc.status_code}")
    message = exc.detail if isinstance(exc.detail, str) else "Ошибка запроса"
    return JSONResponse(
        status_code=exc.status_code,
        content=_content(code, message),
        headers=exc.headers,
    )


def constraint_name(exc: IntegrityError) -> str | None:
    """Имя нарушенного ограничения БД.

    psycopg 3 отдаёт его в `diag.constraint_name`, asyncpg — атрибутом. Если драйвер имени
    не даёт, ищем известные ограничения в тексте ошибки.
    """
    orig = exc.orig
    name = getattr(getattr(orig, "diag", None), "constraint_name", None)
    if name:
        return name
    name = getattr(orig, "constraint_name", None)
    if name:
        return name
    text = str(orig)
    return next((known for known in _INTEGRITY_ERRORS if known in text), None)


async def _integrity_error_handler(_: Request, exc: IntegrityError) -> JSONResponse:
    code, message = _INTEGRITY_ERRORS.get(
        constraint_name(exc) or "", ("CONFLICT", "Нарушено ограничение целостности данных")
    )
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content=_content(code, message))


def register_error_handlers(app: FastAPI) -> None:
    """Единый формат ошибок ТЗ, раздел 10: любой ответ об ошибке — {"detail": {"code", "message"}}."""
    app.add_exception_handler(AppError, _app_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, _validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(IntegrityError, _integrity_error_handler)  # type: ignore[arg-type]
