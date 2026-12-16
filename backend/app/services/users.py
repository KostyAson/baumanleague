"""Аккаунты судей и админов (ТЗ, разделы 4.3, 10; задача 4.2).

Управление штатными аккаунтами панели админа. Аккаунты команд (роль `captain`) здесь не
создаются и не правятся — ими занимаются сервисы команд (ТЗ, 4.1). Сервисы делают flush, но не
commit: транзакцией управляет вызывающий код. Пароли генерируются криптостойким генератором
(`secrets`) и показываются один раз (ТЗ, 11); в БД хранится только bcrypt-хеш. Каждое изменение
пишется в аудит.
"""

from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.security import generate_password, hash_password
from app.models import MatchReferee, User
from app.models.enums import UserRole
from app.services.audit import log_action

# Штатные аккаунты панели админа. Аккаунты команд (captain) здесь не управляются (ТЗ, 4.1).
STAFF_ROLES = (UserRole.ADMIN, UserRole.REFEREE)

# Отличает «аргумент не передан» от «передан None» при частичной правке (снятие ФИО и т.п.).
_UNSET: object = object()


@dataclass(frozen=True)
class CreatedUser:
    """Созданный аккаунт и сгенерированный пароль (показывается один раз)."""

    user: User
    password: str


@dataclass(frozen=True)
class UserPassword:
    """Логин и новый пароль аккаунта (показывается один раз)."""

    login: str
    password: str


async def get_staff_user(session: AsyncSession, user_id: int) -> User:
    """Штатный аккаунт (`admin`/`referee`) или `USER_NOT_FOUND`.

    Аккаунты команд сюда не попадают: они ведутся через эндпоинты команд (задача 4.4).
    """
    user = await session.get(User, user_id)
    if user is None or user.role not in STAFF_ROLES:
        raise NotFoundError("Пользователь не найден", code="USER_NOT_FOUND")
    return user


async def _ensure_login_free(session: AsyncSession, login: str) -> None:
    if await session.scalar(select(User.id).where(User.login == login)) is not None:
        raise ConflictError("LOGIN_EXISTS", "Логин уже занят")


async def list_users(
    session: AsyncSession,
    *,
    role: UserRole | None = None,
    search: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[User], int]:
    """Список штатных аккаунтов (судьи и админы) с фильтром по роли и поиском.

    Поиск без учёта регистра по логину и ФИО; сортировка по логину. Возвращает список и всего.
    """
    conditions: list = [User.role.in_(STAFF_ROLES)]
    if role is not None:
        conditions.append(User.role == role)
    if search is not None and search.strip():
        pattern = f"%{search.strip().lower()}%"
        conditions.append(
            func.lower(User.login).like(pattern)
            | func.lower(func.coalesce(User.full_name, "")).like(pattern)
        )
    order = (func.lower(User.login), User.id)
    items = list(
        await session.scalars(
            select(User).where(*conditions).order_by(*order).limit(limit).offset(offset)
        )
    )
    total = await session.scalar(select(func.count()).select_from(User).where(*conditions))
    return items, total or 0


async def create_user(
    session: AsyncSession,
    *,
    login: str,
    role: UserRole,
    full_name: str | None = None,
    actor_id: int | None = None,
) -> CreatedUser:
    """Создание аккаунта судьи или админа (ТЗ, 4.3). Пароль генерируется и показывается один раз."""
    login = login.strip()
    if not login:
        raise AppError("VALIDATION_ERROR", "Логин не может быть пустым", status_code=422)
    if role not in STAFF_ROLES:
        raise AppError(
            "VALIDATION_ERROR", "Роль должна быть admin или referee", status_code=422
        )
    await _ensure_login_free(session, login)

    password = generate_password()
    user = User(
        login=login,
        password_hash=hash_password(password),
        full_name=full_name.strip() if isinstance(full_name, str) and full_name.strip() else None,
        role=role,
    )
    session.add(user)
    await session.flush()
    await log_action(
        session, actor_id, "user.create", "user", user.id, {"login": login, "role": role.value}
    )
    return CreatedUser(user, password)


async def update_user(
    session: AsyncSession,
    user_id: int,
    *,
    full_name: object = _UNSET,
    is_active: object = _UNSET,
    actor_id: int | None = None,
) -> User:
    """Правка ФИО и блокировки штатного аккаунта (ТЗ, 4.3).

    `login` и `role` неизменяемы. `full_name = None` очищает ФИО. Блокировка и разблокировка
    пишутся в аудит как `user.block` / `user.unblock` (как в `teams.set_account_active`).
    """
    user = await get_staff_user(session, user_id)
    diff: dict = {}
    if full_name is not _UNSET:
        value = full_name.strip() if isinstance(full_name, str) and full_name.strip() else None
        if value != user.full_name:
            diff["full_name"] = value
        user.full_name = value
    if is_active is not _UNSET:
        if is_active != user.is_active:
            diff["is_active"] = is_active
        user.is_active = is_active  # type: ignore[assignment]
    await session.flush()
    if diff:
        action = "user.update"
        if set(diff) == {"is_active"}:
            action = "user.unblock" if user.is_active else "user.block"
        await log_action(session, actor_id, action, "user", user.id, diff)
    return user


async def reset_user_password(
    session: AsyncSession, user_id: int, *, actor_id: int | None = None
) -> UserPassword:
    """Сброс пароля штатного аккаунта: новый пароль показывается один раз (ТЗ, 4.1, 11).

    Увеличение `token_version` отзывает ранее выданные access- и refresh-токены.
    """
    user = await get_staff_user(session, user_id)
    password = generate_password()
    user.password_hash = hash_password(password)
    user.token_version += 1
    await session.flush()
    await log_action(session, actor_id, "user.reset_password", "user", user.id)
    return UserPassword(user.login, password)


async def delete_user(
    session: AsyncSession, user_id: int, *, actor_id: int | None = None
) -> None:
    """Удаление штатного аккаунта (ТЗ, 4.3; задача 3.9).

    Нельзя удалить себя (`CANNOT_DELETE_SELF`) и судью, назначенного на матчи
    (`USER_ASSIGNED_AS_REFEREE`). Записи аудита и заявок сохраняются: их `user_id` сбрасывает
    БД (`ON DELETE SET NULL`, ТЗ, 9). Аккаунт команды здесь не удаляется (`USER_NOT_FOUND`).
    """
    user = await get_staff_user(session, user_id)
    if actor_id is not None and user.id == actor_id:
        raise ConflictError("CANNOT_DELETE_SELF", "Нельзя удалить собственный аккаунт")
    assigned = await session.scalar(
        select(MatchReferee.match_id).where(MatchReferee.user_id == user.id).limit(1)
    )
    if assigned is not None:
        raise ConflictError(
            "USER_ASSIGNED_AS_REFEREE", "Судья назначен на матчи: сначала снимите назначения"
        )

    info = {"login": user.login, "role": user.role.value}
    # Назначения судьи удаляются каскадом БД (ТЗ, 9); явное удаление не зависит от каскада.
    await session.execute(delete(MatchReferee).where(MatchReferee.user_id == user.id))
    await session.delete(user)
    await session.flush()
    await log_action(session, actor_id, "user.delete", "user", user_id, info)
