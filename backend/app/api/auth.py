"""Авторизация: вход, обновление токенов, профиль, смена пароля (ТЗ, разделы 4.1, 10, 11).

Вход выдаёт access- (30 минут) и refresh-токены (14 дней). Ограничение частоты входа —
счётчик в памяти по паре (IP, логин). Смена пароля отзывает все токены пользователя.
"""

import jwt
from fastapi import APIRouter, Request, Response, status

from app.api.deps import CurrentUser, SessionDep
from app.core.errors import AppError
from app.core.rate_limit import login_rate_limiter
from app.core.security import decode_token
from app.schemas.auth import (
    ChangePasswordRequest,
    CurrentUserOut,
    LoginRequest,
    RefreshRequest,
    TokenPair,
)
from app.schemas.common import ErrorResponse
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])

UNAUTHORIZED_RESPONSE = {401: {"model": ErrorResponse, "description": "Не авторизовано"}}
_BAD_CREDENTIALS_RESPONSE = {
    401: {"model": ErrorResponse, "description": "Неверные учётные данные"}
}
_TOO_MANY_RESPONSE = {429: {"model": ErrorResponse, "description": "Слишком много попыток входа"}}
_VALIDATION_RESPONSE = {422: {"model": ErrorResponse, "description": "Некорректные данные"}}


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _token_pair(tokens: auth_service.TokenPair) -> TokenPair:
    return TokenPair(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        expires_in=tokens.expires_in,
    )


@router.post(
    "/login",
    response_model=TokenPair,
    responses={**_BAD_CREDENTIALS_RESPONSE, **_TOO_MANY_RESPONSE},
    summary="Вход: access- и refresh-токены",
)
async def login(payload: LoginRequest, request: Request, session: SessionDep) -> TokenPair:
    """Вход по логину и паролю (ТЗ, 4.1). Ограничивает частоту неудачных попыток."""
    key = (_client_ip(request), payload.login)
    if login_rate_limiter.is_blocked(key):
        raise AppError("TOO_MANY_ATTEMPTS", "Слишком много попыток входа", status_code=429)
    try:
        user = await auth_service.authenticate(session, payload.login, payload.password)
    except AppError as exc:
        if exc.code == "INVALID_CREDENTIALS":
            login_rate_limiter.register_failure(key)
        raise
    login_rate_limiter.reset(key)
    return _token_pair(auth_service.issue_tokens(user))


@router.post("/refresh", response_model=TokenPair, responses=UNAUTHORIZED_RESPONSE)
async def refresh(payload: RefreshRequest, session: SessionDep) -> TokenPair:
    """Новая пара токенов по refresh-токену (ТЗ, 4.1).

    Токен должен быть типа `refresh`; версия токенов сверяется с текущей, поэтому после смены
    или сброса пароля старый refresh-токен не действует.
    """
    try:
        token_payload = decode_token(payload.refresh_token, "refresh")
    except jwt.InvalidTokenError as exc:
        raise AppError("UNAUTHORIZED", "Недействительный refresh-токен", status_code=401) from exc
    try:
        user_id = int(token_payload["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AppError("UNAUTHORIZED", "Недействительный refresh-токен", status_code=401) from exc
    user = await auth_service.get_user(session, user_id)
    if user is None:
        raise AppError("UNAUTHORIZED", "Пользователь не найден", status_code=401)
    if not user.is_active:
        raise AppError("ACCOUNT_BLOCKED", "Аккаунт заблокирован", status_code=403)
    if token_payload.get("ver") != user.token_version:
        raise AppError("TOKEN_REVOKED", "Токен отозван, войдите заново", status_code=401)
    return _token_pair(auth_service.issue_tokens(user))


@router.get("/me", response_model=CurrentUserOut, responses=UNAUTHORIZED_RESPONSE)
async def me(user: CurrentUser) -> CurrentUserOut:
    """Профиль текущего пользователя (ТЗ, 4.1)."""
    return CurrentUserOut.model_validate(user)


@router.post(
    "/change-password",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={**UNAUTHORIZED_RESPONSE, **_VALIDATION_RESPONSE},
    summary="Смена пароля",
)
async def change_password(
    payload: ChangePasswordRequest, user: CurrentUser, session: SessionDep
) -> Response:
    """Смена пароля (ТЗ, 4.1): все токены отзываются, клиент входит заново.

    Возвращает `204 No Content`: увеличенная версия токенов делает текущие access- и
    refresh-токены недействительными.
    """
    await auth_service.change_password(
        session,
        user,
        old_password=payload.old_password,
        new_password=payload.new_password,
        actor_id=user.id,
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
