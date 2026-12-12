from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse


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


async def _app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": {"code": exc.code, "message": exc.message}},
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error_handler)  # type: ignore[arg-type]
