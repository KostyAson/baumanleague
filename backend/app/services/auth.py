"""Авторизация: вход, выдача токенов, смена пароля (ТЗ, разделы 4.1, 11).

Сервисы делают flush, но не commit: транзакцией управляет вызывающий код.
Пароли хранятся только как bcrypt-хеш. Токены подписаны JWT и несут версию токенов
пользователя (`ver`), поэтому смена или сброс пароля отзывают ранее выданные токены.
"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AppError
from app.core.security import create_token, hash_password, verify_password
from app.models import User
from app.services.audit import log_action

# Фиктивный bcrypt-хеш для несуществующего логина. Пароль сверяется всегда, поэтому время ответа
# не выдаёт, есть такой пользователь или нет: иначе по таймингу можно перебирать логины (ТЗ, 11).
_DUMMY_PASSWORD_HASH = hash_password("invalid-credentials-placeholder")


@dataclass(frozen=True)
class TokenPair:
    """Пара токенов на выходе входа и обновления. `expires_in` — время жизни access в секундах."""

    access_token: str
    refresh_token: str
    expires_in: int


async def get_user_by_login(session: AsyncSession, login: str) -> User | None:
    return await session.scalar(select(User).where(User.login == login))


async def get_user(session: AsyncSession, user_id: int) -> User | None:
    return await session.get(User, user_id)


def issue_tokens(user: User) -> TokenPair:
    """Выдаёт access- и refresh-токены с текущей версией токенов пользователя."""
    access_token = create_token(user.id, "access", token_version=user.token_version)
    refresh_token = create_token(user.id, "refresh", token_version=user.token_version)
    return TokenPair(access_token, refresh_token, settings.access_token_ttl_minutes * 60)


async def authenticate(session: AsyncSession, login: str, password: str) -> User:
    """Проверяет логин и пароль. Заблокированный аккаунт не входит (ТЗ, 4.1).

    Для несуществующего логина пароль всё равно сверяется с фиктивным хешем, чтобы ответ
    не отличался по времени от неверного пароля (защита от перебора логинов).
    """
    user = await get_user_by_login(session, login)
    password_hash = user.password_hash if user is not None else _DUMMY_PASSWORD_HASH
    password_ok = verify_password(password, password_hash)
    if user is None or not password_ok:
        raise AppError("INVALID_CREDENTIALS", "Неверный логин или пароль", status_code=401)
    if not user.is_active:
        raise AppError("ACCOUNT_BLOCKED", "Аккаунт заблокирован", status_code=403)
    return user


async def change_password(
    session: AsyncSession,
    user: User,
    *,
    old_password: str,
    new_password: str,
    actor_id: int | None = None,
) -> None:
    """Смена пароля: проверяет старый, задаёт новый и отзывает все токены (ТЗ, 4.1).

    Увеличение `token_version` делает недействительными и access-, и refresh-токены: клиент
    должен войти заново.
    """
    if not verify_password(old_password, user.password_hash):
        raise AppError("INVALID_CREDENTIALS", "Неверный текущий пароль", status_code=401)
    if len(new_password) < settings.min_password_length:
        raise AppError(
            "VALIDATION_ERROR",
            f"Пароль должен быть не короче {settings.min_password_length} символов",
            status_code=422,
        )
    user.password_hash = hash_password(new_password)
    user.token_version += 1
    await session.flush()
    # Пароль в аудит не пишем — только факт смены.
    await log_action(session, actor_id, "user.change_password", "user", user.id)
