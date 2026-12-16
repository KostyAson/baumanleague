"""Игроки: создание, поиск дублей и правка данных (ТЗ, разделы 4.3, 5 п. 7, 6.2).

Сервисы делают flush, но не commit: транзакцией управляет вызывающий код. Каждое изменение
пишется в аудит. Права проверяет вызывающий код; при `team_id` (аккаунт команды) сервис
дополнительно разрешает правку только игрока текущего состава этой команды.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.models import (
    Match,
    MatchEvent,
    MatchLineup,
    Player,
    PlayerAward,
    SquadApplication,
    SquadMembership,
    Team,
)
from app.services.audit import log_action

# Поля, которые можно менять через update_player. Признак «легионер» меняется только через
# legionnaires.set_legionnaire (ТЗ, 4.3, 6.8), остальные поля — через профильные операции.
EDITABLE_PLAYER_FIELDS = frozenset({"last_name", "first_name", "middle_name", "birth_date"})

# Диапазон номера на футболке такой же, как ограничение БД squad_membership.shirt_number.
SHIRT_NUMBER_MIN = 0
SHIRT_NUMBER_MAX = 999


@dataclass(frozen=True)
class CreatedPlayer:
    """Созданный игрок и найденные при создании дубли (ФИО + дата рождения)."""

    player: Player
    duplicates: list[Player]


async def get_player(session: AsyncSession, player_id: int) -> Player:
    player = await session.get(Player, player_id)
    if player is None:
        raise NotFoundError("Игрок не найден", code="PLAYER_NOT_FOUND")
    return player


async def find_duplicate_players(
    session: AsyncSession,
    last_name: str,
    first_name: str,
    birth_date: date | None,
    middle_name: str | None = None,
) -> list[Player]:
    """Игроки с теми же ФИО и датой рождения (без учёта регистра). Нужны и при подаче
    заявки `new_player`, и при создании игрока админом (ТЗ, 6.2)."""
    query = select(Player).where(
        func.lower(Player.last_name) == last_name.strip().lower(),
        func.lower(Player.first_name) == first_name.strip().lower(),
    )
    query = query.where(
        Player.birth_date.is_(None) if birth_date is None else Player.birth_date == birth_date
    )
    if middle_name:
        query = query.where(
            (Player.middle_name.is_(None))
            | (func.lower(Player.middle_name) == middle_name.strip().lower())
        )
    return list(await session.scalars(query.order_by(Player.id)))


async def create_player(
    session: AsyncSession,
    *,
    last_name: str,
    first_name: str,
    middle_name: str | None = None,
    birth_date: date | None = None,
    photo_url: str | None = None,
    is_legionnaire: bool = False,
    external_id: str | None = None,
    actor_id: int | None = None,
) -> CreatedPlayer:
    """Создание игрока админом без заявки (ТЗ, 6.2).

    Дубли по ФИО и дате рождения не блокируют создание: они возвращаются в `duplicates`,
    чтобы админ их увидел и при необходимости отменил создание.
    """
    duplicates = await find_duplicate_players(
        session, last_name, first_name, birth_date, middle_name
    )
    player = Player(
        last_name=last_name,
        first_name=first_name,
        middle_name=middle_name,
        birth_date=birth_date,
        photo_url=photo_url,
        is_legionnaire=is_legionnaire,
        external_id=external_id,
    )
    session.add(player)
    await session.flush()
    await log_action(
        session,
        actor_id,
        "player.create",
        "player",
        player.id,
        {
            "last_name": last_name,
            "first_name": first_name,
            "birth_date": birth_date.isoformat() if birth_date else None,
            "is_legionnaire": is_legionnaire,
            "duplicates": [duplicate.id for duplicate in duplicates],
        },
    )
    return CreatedPlayer(player, duplicates)


async def update_player(
    session: AsyncSession,
    player_id: int,
    data: Mapping[str, Any],
    *,
    team_id: int | None = None,
    actor_id: int | None = None,
) -> Player:
    """Правка ФИО и даты рождения игрока (ТЗ, 4.3).

    `data` — набор полей для изменения; менять можно только ФИО и дату рождения.
    `team_id` задаётся для аккаунта команды: править разрешено только игрока её текущего
    состава. Признак «легионер» меняется только через `legionnaires.set_legionnaire` (ТЗ, 6.8):
    любой недопустимый ключ (в том числе `is_legionnaire`) приводит к ошибке `VALIDATION_ERROR`.
    """
    player = await get_player(session, player_id)
    if team_id is not None:
        # Отложенный импорт, чтобы не было цикла: squads импортирует players.
        from app.services.squads import get_active_membership

        membership = await get_active_membership(session, player_id)
        if membership is None or membership.team_id != team_id:
            raise PermissionDeniedError(
                "Игрок не состоит в вашей команде", code="PLAYER_NOT_IN_TEAM"
            )

    unknown = set(data) - EDITABLE_PLAYER_FIELDS
    if unknown:
        raise AppError(
            "VALIDATION_ERROR",
            f"Через update_player нельзя менять поля: {', '.join(sorted(unknown))}",
        )

    diff: dict[str, Any] = {}
    for field in ("last_name", "first_name"):
        if field in data:
            value = data[field]
            if not isinstance(value, str) or not value.strip():
                raise AppError("VALIDATION_ERROR", "Фамилия и имя не могут быть пустыми")
            value = value.strip()
            if value != getattr(player, field):
                diff[field] = value
            setattr(player, field, value)
    if "middle_name" in data:
        raw = data["middle_name"]
        middle_name = raw.strip() if isinstance(raw, str) and raw.strip() else None
        if middle_name != player.middle_name:
            diff["middle_name"] = middle_name
        player.middle_name = middle_name
    if "birth_date" in data:
        birth_date = data["birth_date"]
        if birth_date is not None and not isinstance(birth_date, date):
            raise AppError("VALIDATION_ERROR", "Дата рождения указана неверно")
        if birth_date != player.birth_date:
            diff["birth_date"] = birth_date.isoformat() if birth_date else None
        player.birth_date = birth_date

    await session.flush()
    if diff:
        await log_action(session, actor_id, "player.update", "player", player.id, diff)
    return player


async def set_shirt_number(
    session: AsyncSession, membership_id: int, number: int | None, *, actor_id: int | None = None
) -> SquadMembership:
    """Номер игрока в заявке команды (ТЗ, раздел 5, п. 7). `None` очищает номер."""
    if number is not None and not (SHIRT_NUMBER_MIN <= number <= SHIRT_NUMBER_MAX):
        raise AppError(
            "VALIDATION_ERROR", f"Номер должен быть от {SHIRT_NUMBER_MIN} до {SHIRT_NUMBER_MAX}"
        )
    membership = await session.get(SquadMembership, membership_id)
    if membership is None:
        raise NotFoundError("Членство не найдено", code="MEMBERSHIP_NOT_FOUND")
    old = membership.shirt_number
    membership.shirt_number = number
    await session.flush()
    await log_action(
        session,
        actor_id,
        "squad.set_shirt_number",
        "squad_membership",
        membership.id,
        {"from": old, "to": number},
    )
    return membership


async def _count(session: AsyncSession, model, *conditions) -> int:
    """Число записей модели по условиям (0, если ни одной)."""
    return await session.scalar(select(func.count()).select_from(model).where(*conditions)) or 0


async def _player_references(session: AsyncSession, player_id: int) -> dict[str, int]:
    """Ссылки на игрока из других таблиц (задача 3.7): имя ссылки -> число записей.

    Нулевые счётчики не попадают в результат.
    """
    counters = {
        "членства": await _count(
            session, SquadMembership, SquadMembership.player_id == player_id
        ),
        "составы на матчи": await _count(
            session, MatchLineup, MatchLineup.player_id == player_id
        ),
        "события матчей": await _count(
            session,
            MatchEvent,
            (MatchEvent.player_id == player_id)
            | (MatchEvent.assist_player_id == player_id),
        ),
        "MVP матчей": await _count(session, Match, Match.mvp_player_id == player_id),
        "награды": await _count(session, PlayerAward, PlayerAward.player_id == player_id),
        "заявки": await _count(
            session, SquadApplication, SquadApplication.player_id == player_id
        ),
    }
    return {name: count for name, count in counters.items() if count}


async def delete_player(
    session: AsyncSession, player_id: int, *, actor_id: int | None = None
) -> str | None:
    """Удаление игрока (ТЗ, 4.3; задача 3.7). Только игрок без ссылок в истории.

    Запрещено, если есть членства, составы на матчи, события, MVP, награды или заявки:
    409 `IN_USE` со списком ссылок в `message`. Отметка капитана у команды снимается явно:
    `team.captain_player_id` сбрасывает и БД (`ON DELETE SET NULL`), но явный сброс не зависит
    от того, включён ли каскад в конкретной БД.

    Возвращает URL прежнего фото игрока: файл удаляет вызывающий код после commit
    (конвенция `services/files.py`).
    """
    player = await get_player(session, player_id)
    references = await _player_references(session, player.id)
    if references:
        listed = ", ".join(f"{name}: {count}" for name, count in references.items())
        raise ConflictError("IN_USE", f"Игрок используется: {listed}")

    captain_of = list(
        await session.scalars(select(Team).where(Team.captain_player_id == player.id))
    )
    for team in captain_of:
        team.captain_player_id = None
    info = {
        "last_name": player.last_name,
        "first_name": player.first_name,
        "middle_name": player.middle_name,
        "birth_date": player.birth_date.isoformat() if player.birth_date else None,
        "captain_of": [team.id for team in captain_of],
    }
    photo_url = player.photo_url
    await session.flush()
    await session.delete(player)
    await session.flush()
    await log_action(session, actor_id, "player.delete", "player", player_id, info)
    return photo_url
