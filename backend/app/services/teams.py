"""Команды и их аккаунты (ТЗ, разделы 4.1, 4.2).

Сервисы делают flush, но не commit: транзакцией управляет вызывающий код.
Команда и аккаунт создаются в одной транзакции, поэтому команды без аккаунта не бывает.
Удаление команды разрешено, только если на неё нет ссылок в истории (задача 3.6).
"""

import re
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.security import generate_password, hash_password
from app.models import (
    Match,
    Player,
    PlayerAward,
    SquadApplication,
    SquadMembership,
    Team,
    TournamentTeam,
    User,
)
from app.models.enums import UserRole
from app.services.audit import log_action

LOGIN_PREFIX = "team-"
LOGIN_MAX_BASE_LENGTH = 40

_TRANSLIT = dict(
    zip(
        "абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
        [
            "a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p",
            "r", "s", "t", "u", "f", "h", "ts", "ch", "sh", "sch", "", "y", "", "e", "yu", "ya",
        ],
        strict=True,
    )
)


@dataclass(frozen=True)
class TeamCredentials:
    """Логин и пароль в открытом виде. Показываются админу один раз и нигде не хранятся."""

    login: str
    password: str


@dataclass(frozen=True)
class CreatedTeam:
    team: Team
    account: User
    credentials: TeamCredentials


def slugify_login(short_name: str) -> str:
    """«СМ-7» -> «sm-7»: транслитерация, латиница, цифры и дефисы."""
    transliterated = "".join(_TRANSLIT.get(ch, ch) for ch in short_name.lower())
    slug = re.sub(r"[^a-z0-9]+", "-", transliterated).strip("-")
    return slug[:LOGIN_MAX_BASE_LENGTH] or "team"


async def generate_unique_login(session: AsyncSession, short_name: str) -> str:
    """`team-sm7`, при занятом логине — `team-sm7-2`, `team-sm7-3` и т.д."""
    base = f"{LOGIN_PREFIX}{slugify_login(short_name)}"
    taken = set(
        await session.scalars(select(User.login).where(User.login.like(f"{base}%")))
    )
    if base not in taken:
        return base
    number = 2
    while f"{base}-{number}" in taken:
        number += 1
    return f"{base}-{number}"


async def _ensure_can_be_captain(
    session: AsyncSession, player_id: int, *, except_team_id: int | None = None
) -> None:
    if await session.get(Player, player_id) is None:
        raise NotFoundError("Игрок не найден", code="PLAYER_NOT_FOUND")
    query = select(Team.id).where(Team.captain_player_id == player_id)
    if except_team_id is not None:
        query = query.where(Team.id != except_team_id)
    if await session.scalar(query) is not None:
        raise ConflictError("PLAYER_ALREADY_CAPTAIN", "Игрок уже является капитаном другой команды")


async def create_team(
    session: AsyncSession,
    *,
    name: str,
    short_name: str,
    captain_player_id: int | None = None,
    external_id: str | None = None,
    actor_id: int | None = None,
) -> CreatedTeam:
    if captain_player_id is not None:
        await _ensure_can_be_captain(session, captain_player_id)

    team = Team(
        name=name,
        short_name=short_name,
        captain_player_id=captain_player_id,
        external_id=external_id,
    )
    session.add(team)
    await session.flush()

    login = await generate_unique_login(session, short_name)
    password = generate_password()
    account = User(
        login=login,
        password_hash=hash_password(password),
        full_name=name,
        role=UserRole.CAPTAIN,
        team_id=team.id,
    )
    session.add(account)
    await session.flush()

    await log_action(
        session,
        actor_id,
        "team.create",
        "team",
        team.id,
        {"name": name, "short_name": short_name, "captain_player_id": captain_player_id},
    )
    await log_action(
        session, actor_id, "user.create", "user", account.id, {"login": login, "role": "captain"}
    )
    return CreatedTeam(team, account, TeamCredentials(login, password))


async def get_team(session: AsyncSession, team_id: int) -> Team:
    team = await session.get(Team, team_id)
    if team is None:
        raise NotFoundError("Команда не найдена", code="TEAM_NOT_FOUND")
    return team


async def update_team(
    session: AsyncSession,
    team_id: int,
    *,
    name: str | None = None,
    short_name: str | None = None,
    actor_id: int | None = None,
) -> Team:
    """Правка названия команды (только админ). Логин аккаунта не меняется: он генерируется
    один раз при создании команды (ТЗ, 4.1)."""
    team = await get_team(session, team_id)
    diff: dict[str, str] = {}
    if name is not None:
        if not name.strip():
            raise AppError("VALIDATION_ERROR", "Название команды не может быть пустым")
        team.name = name.strip()
        diff["name"] = team.name
    if short_name is not None:
        if not short_name.strip():
            raise AppError("VALIDATION_ERROR", "Короткое название команды не может быть пустым")
        team.short_name = short_name.strip()
        diff["short_name"] = team.short_name
    await session.flush()
    if diff:
        await log_action(session, actor_id, "team.update", "team", team.id, diff)
    return team


async def set_captain(
    session: AsyncSession, team_id: int, player_id: int | None, *, actor_id: int | None = None
) -> Team:
    """Назначает, меняет или снимает (None) капитана. Игрок не обязан состоять в команде."""
    team = await get_team(session, team_id)
    if player_id is not None:
        await _ensure_can_be_captain(session, player_id, except_team_id=team_id)
    old = team.captain_player_id
    team.captain_player_id = player_id
    await session.flush()
    await log_action(
        session, actor_id, "team.set_captain", "team", team.id, {"from": old, "to": player_id}
    )
    return team


async def _get_account(session: AsyncSession, team_id: int) -> User:
    account = await session.scalar(select(User).where(User.team_id == team_id))
    if account is None:
        raise NotFoundError("Аккаунт команды не найден", code="ACCOUNT_NOT_FOUND")
    return account


async def reset_team_password(
    session: AsyncSession, team_id: int, *, actor_id: int | None = None
) -> TeamCredentials:
    """Новый пароль показывается один раз. Старые refresh-токены перестают действовать."""
    account = await _get_account(session, team_id)
    password = generate_password()
    account.password_hash = hash_password(password)
    account.token_version += 1
    await session.flush()
    await log_action(session, actor_id, "user.reset_password", "user", account.id)
    return TeamCredentials(account.login, password)


async def set_account_active(
    session: AsyncSession, team_id: int, is_active: bool, *, actor_id: int | None = None
) -> User:
    """Блокировка и разблокировка аккаунта команды."""
    account = await _get_account(session, team_id)
    account.is_active = is_active
    await session.flush()
    await log_action(
        session,
        actor_id,
        "user.unblock" if is_active else "user.block",
        "user",
        account.id,
    )
    return account


async def _count(session: AsyncSession, model, *conditions) -> int:
    """Число записей модели по условиям (0, если ни одной)."""
    return await session.scalar(select(func.count()).select_from(model).where(*conditions)) or 0


async def _team_references(session: AsyncSession, team_id: int) -> dict[str, int]:
    """Ссылки на команду из других таблиц (задача 3.6): имя ссылки -> число записей.

    Аккаунт команды ссылкой не считается: он удаляется каскадом вместе с командой (ТЗ, 9).
    Нулевые счётчики не попадают в результат.
    """
    counters = {
        "членства": await _count(
            session, SquadMembership, SquadMembership.team_id == team_id
        ),
        "матчи": await _count(
            session,
            Match,
            (Match.home_team_id == team_id) | (Match.away_team_id == team_id),
        ),
        "участие в турнирах": await _count(
            session, TournamentTeam, TournamentTeam.team_id == team_id
        ),
        "награды": await _count(session, PlayerAward, PlayerAward.team_id == team_id),
        "заявки": await _count(
            session,
            SquadApplication,
            (SquadApplication.team_id == team_id)
            | (SquadApplication.from_team_id == team_id),
        ),
    }
    return {name: count for name, count in counters.items() if count}


async def delete_team(
    session: AsyncSession, team_id: int, *, actor_id: int | None = None
) -> None:
    """Удаление команды (ТЗ, 4.1; задача 3.6). Только команда без ссылок в истории.

    Запрещено, если есть членства, матчи, участие в турнирах, награды или заявки:
    409 `IN_USE` со списком ссылок в `.message`. Аккаунт команды удаляется вместе с командой
    (ТЗ, 9); у турнира, где команда была победителем, `winner_team_id` сбрасывает БД
    (`ON DELETE SET NULL`).
    """
    team = await get_team(session, team_id)
    references = await _team_references(session, team.id)
    if references:
        listed = ", ".join(f"{name}: {count}" for name, count in references.items())
        raise ConflictError("IN_USE", f"Команда используется: {listed}")

    info = {"name": team.name, "short_name": team.short_name}
    # Аккаунт команды удаляется каскадом БД (ТЗ, 9); явное удаление не зависит от каскада и
    # снимает объект из сессии.
    account = await session.scalar(select(User).where(User.team_id == team.id))
    if account is not None:
        await session.delete(account)
        await session.flush()
    await session.delete(team)
    await session.flush()
    await log_action(session, actor_id, "team.delete", "team", team_id, info)
