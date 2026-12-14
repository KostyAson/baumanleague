"""Общие схемы ответов API (ТЗ, раздел 10).

`Page` — единый формат постраничного списка, `ErrorResponse` — формат ошибки для описания ответов
в OpenAPI (`responses=` у эндпоинтов).
"""

from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    """Постраничный ответ списка (ТЗ, раздел 10): элементы и общие числа страницы."""

    items: list[T]
    total: int
    limit: int
    offset: int


class ErrorField(BaseModel):
    """Одно поле ошибки валидации (ТЗ, раздел 10): имя поля и сообщение."""

    field: str
    message: str


class ErrorDetail(BaseModel):
    """Тело ошибки: код из ТЗ, сообщение и (для ошибок валидации) список полей."""

    code: str
    message: str
    fields: list[ErrorField] | None = None


class ErrorResponse(BaseModel):
    """Единый формат ошибки (ТЗ, раздел 10): ``{"detail": {"code": ..., "message": ...}}``."""

    detail: ErrorDetail


class MediaFileOut(BaseModel):
    """Результат загрузки изображения: публичный URL файла (ТЗ, 6.10)."""

    url: str
