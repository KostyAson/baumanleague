"""Единый формат ошибок (ТЗ, раздел 10).

Временный роутер подключается к тому же приложению, что и в продакшене (`app.main`), чтобы
тесты проверяли реально зарегистрированные обработчики. Все ветки бросают ошибку до обращения
к БД, поэтому тесты не меняют данные.
"""

from collections.abc import Iterator

import pytest
from fastapi import APIRouter, HTTPException
from httpx import AsyncClient
from sqlalchemy.exc import IntegrityError

from app.core.errors import AppError, ConflictError, NotFoundError, constraint_name
from app.main import app

_router = APIRouter(prefix="/_errors", tags=["_errors"])


class _FakeDiagnostics:
    """Аналог psycopg 3 `Diagnostics`: имя ограничения лежит в `diag.constraint_name`."""

    def __init__(self, constraint_name: str | None) -> None:
        self.constraint_name = constraint_name


class _FakeDriverError(Exception):
    """Минимальная замена ошибки драйвера БД."""

    def __init__(self, constraint_name: str | None = None, text: str = "") -> None:
        super().__init__(text)
        self.diag = _FakeDiagnostics(constraint_name)


class _FakeAsyncpgError(Exception):
    """Аналог ошибки asyncpg: имя ограничения — атрибут самой ошибки, без diag."""

    def __init__(self, constraint_name: str) -> None:
        super().__init__("asyncpg error")
        self.constraint_name = constraint_name


def _integrity_error(constraint_name: str | None = None, *, text: str = "") -> IntegrityError:
    return IntegrityError("INSERT INTO ...", {}, _FakeDriverError(constraint_name, text))


@_router.get("/app-error")
async def _app_error() -> None:
    raise AppError("CUSTOM_ERROR", "Ошибка бизнес-логики", status_code=503)


@_router.get("/not-found")
async def _not_found() -> None:
    raise NotFoundError()


@_router.get("/conflict")
async def _conflict() -> None:
    raise ConflictError("LEGIONNAIRE_LIMIT", "В составе уже есть легионер")


@_router.get("/validated")
async def _validated(limit: int) -> dict[str, int]:
    return {"limit": limit}


@_router.get("/http-exception")
async def _http_exception(status_code: int = 403) -> None:
    raise HTTPException(status_code=status_code, detail="Текст ошибки", headers={"X-Reason": "test"})


@_router.post("/post-only")
async def _post_only() -> dict[str, bool]:
    return {"ok": True}


@_router.get("/integrity")
async def _integrity(constraint: str | None = None) -> None:
    raise _integrity_error(constraint)


@pytest.fixture
def error_routes() -> Iterator[None]:
    """Добавляет временные маршруты в приложение и убирает их после теста."""
    routes = list(app.router.routes)
    app.include_router(_router)
    yield
    app.router.routes = routes


async def test_app_error_format(client: AsyncClient, error_routes: None) -> None:
    response = await client.get("/_errors/app-error")

    assert response.status_code == 503
    assert response.json() == {"detail": {"code": "CUSTOM_ERROR", "message": "Ошибка бизнес-логики"}}


async def test_not_found_error(client: AsyncClient, error_routes: None) -> None:
    response = await client.get("/_errors/not-found")

    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "NOT_FOUND", "message": "Объект не найден"}}


async def test_conflict_error(client: AsyncClient, error_routes: None) -> None:
    response = await client.get("/_errors/conflict")

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "LEGIONNAIRE_LIMIT"


async def test_validation_error(client: AsyncClient, error_routes: None) -> None:
    response = await client.get("/_errors/validated")

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "VALIDATION_ERROR"
    assert [field["field"] for field in detail["fields"]] == ["limit"]
    assert all(isinstance(field["message"], str) for field in detail["fields"])


async def test_valid_request_passes(client: AsyncClient, error_routes: None) -> None:
    response = await client.get("/_errors/validated", params={"limit": 5})

    assert response.status_code == 200
    assert response.json() == {"limit": 5}


@pytest.mark.parametrize(
    ("status_code", "code"),
    [(401, "UNAUTHORIZED"), (403, "FORBIDDEN"), (418, "HTTP_418")],
)
async def test_http_exception_codes(
    client: AsyncClient, error_routes: None, status_code: int, code: str
) -> None:
    response = await client.get("/_errors/http-exception", params={"status_code": status_code})

    assert response.status_code == status_code
    assert response.json() == {"detail": {"code": code, "message": "Текст ошибки"}}
    assert response.headers["x-reason"] == "test"


async def test_method_not_allowed(client: AsyncClient, error_routes: None) -> None:
    response = await client.get("/_errors/post-only")

    assert response.status_code == 405
    assert response.json()["detail"]["code"] == "METHOD_NOT_ALLOWED"


async def test_unknown_route(client: AsyncClient) -> None:
    response = await client.get("/api/v1/no-such-route")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "NOT_FOUND"

    # Временные маршруты из тестов выше не должны остаться в приложении.
    schema = await client.get("/openapi.json")
    assert "/_errors" not in schema.text


@pytest.mark.parametrize(
    ("constraint", "code"),
    [
        ("uq_squad_application_one_unresolved_per_player", "PLAYER_HAS_PENDING_APPLICATION"),
        ("uq_team_captain_player_id", "PLAYER_ALREADY_CAPTAIN"),
        ("ex_squad_membership_player_period", "PLAYER_NOT_FREE_AGENT"),
        ("uq_user_login", "CONFLICT"),
        (None, "CONFLICT"),
    ],
)
async def test_integrity_error_mapping(
    client: AsyncClient, error_routes: None, constraint: str | None, code: str
) -> None:
    params = {"constraint": constraint} if constraint is not None else {}
    response = await client.get("/_errors/integrity", params=params)

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == code


def test_constraint_name_from_error_text() -> None:
    """Драйвер без diag: имя ограничения достаём из текста ошибки."""
    text = 'duplicate key value violates unique constraint "uq_team_captain_player_id"'

    assert constraint_name(_integrity_error(text=text)) == "uq_team_captain_player_id"
    assert constraint_name(_integrity_error("uq_user_login")) == "uq_user_login"
    assert constraint_name(_integrity_error()) is None


def test_constraint_name_from_driver_attribute() -> None:
    exc = IntegrityError("INSERT INTO ...", {}, _FakeAsyncpgError("uq_user_login"))

    assert constraint_name(exc) == "uq_user_login"
