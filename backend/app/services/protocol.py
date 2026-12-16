"""Протокол матча: составы, события, счёт, закрытие и судьи (ТЗ, раздел 8).

Сервисы делают flush, но не commit: транзакцией управляет вызывающий код. Каждое изменение
пишется в аудит. Проверки при закрытии протокола — из раздела 8 ТЗ.

«Дата матча» для проверки членства — дата `scheduled_at` в часовом поясе лиги (`settings.timezone`).
Правку состава аккаунтом команды ограничивает параметр `captain_team_id` (ТЗ, раздел 14 п. 8):
менять можно только свой состав, но в любое время, пока протокол не закрыт.

Продвижение победителя по сетке кубка, определение победителя суперкубка и обновление статуса
турнира выполняются после фиксации результата (`close_protocol`) и при повторном открытии
(`reopen_protocol`) — задачи 2.9–2.11.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.models import (
    Match,
    MatchEvent,
    MatchLineup,
    MatchReferee,
    SquadMembership,
    Tournament,
    User,
)
from app.models.enums import (
    EventType,
    MatchStatus,
    ProtocolStatus,
    TechnicalResult,
    TournamentType,
    UserRole,
)
from app.services.audit import log_action
from app.services.bracket import advance_winner, retract_winner
from app.services.schedule import get_match
from app.services.supercup import record_supercup_winner, retract_supercup_winner
from app.services.tournament_status import update_status_after_close, update_status_after_reopen

# События-голы и события, к которым можно указать ассистента
GOAL_EVENTS = (EventType.GOAL, EventType.PENALTY_GOAL)
TECHNICAL_WIN_SCORE = 5
MINUTE_MIN, MINUTE_MAX = 1, 60


@dataclass(frozen=True)
class EventInput:
    """Одно событие для `set_events`. Ассистент и минута необязательны."""

    type: EventType
    player_id: int
    assist_player_id: int | None = None
    minute: int | None = None


def _ensure_open(match: Match) -> None:
    """Протокол открыт и матч не отменён (ТЗ, раздел 8)."""
    if match.protocol_status == ProtocolStatus.CLOSED:
        raise AppError("PROTOCOL_CLOSED", "Протокол матча закрыт")
    if match.status == MatchStatus.CANCELLED:
        raise AppError("MATCH_CANCELLED", "Матч отменён")


def _match_date(match: Match) -> date:
    """Дата матча в часовом поясе лиги (ТЗ, 3.7). Без даты — сегодняшняя."""
    if match.scheduled_at is None:
        return date.today()
    return match.scheduled_at.astimezone(ZoneInfo(settings.timezone)).date()


async def _is_in_team_on(
    session: AsyncSession, player_id: int, team_id: int, on: date
) -> bool:
    """Состоит ли игрок в команде на дату: `[joined_on, left_on)` (ТЗ, 6.2)."""
    found = await session.scalar(
        select(SquadMembership.id)
        .where(
            SquadMembership.player_id == player_id,
            SquadMembership.team_id == team_id,
            SquadMembership.joined_on <= on,
            (SquadMembership.left_on.is_(None)) | (SquadMembership.left_on > on),
        )
        .limit(1)
    )
    return found is not None


async def _load_lineup_map(session: AsyncSession, match_id: int) -> dict[int, int]:
    """player_id -> team_id по составу матча."""
    rows = await session.scalars(select(MatchLineup).where(MatchLineup.match_id == match_id))
    return {row.player_id: row.team_id for row in rows}


async def set_lineup(
    session: AsyncSession,
    match_id: int,
    team_id: int,
    players: Sequence[tuple[int, int | None, bool]],
    *,
    actor_id: int | None = None,
    captain_team_id: int | None = None,
) -> list[MatchLineup]:
    """Полная замена состава одной команды на матч (ТЗ, раздел 8).

    `players` — список `(player_id, shirt_number, is_goalkeeper)`. Состав заменяется целиком:
    прежние записи команды удаляются. Проверки: протокол открыт, матч не отменён, команда
    участвует в матче, каждый игрок состоит в команде на дату матча, ровно один вратарь,
    игроки не повторяются.

    `captain_team_id` задаётся для аккаунта команды: менять можно только свой состав (ТЗ,
    раздел 14 п. 8), иначе 403. Время матча роли не играет: состав меняется, пока протокол не
    закрыт (`PROTOCOL_CLOSED`). Судья и админ ограничения не имеют (`captain_team_id=None`).
    """
    match = await get_match(session, match_id)
    _ensure_open(match)
    if team_id not in (match.home_team_id, match.away_team_id):
        raise AppError("TEAM_NOT_IN_MATCH", "Команда не участвует в этом матче")
    if captain_team_id is not None and captain_team_id != team_id:
        raise PermissionDeniedError("Аккаунт команды может менять только свой состав")

    player_ids = [player_id for player_id, _, _ in players]
    if len(set(player_ids)) != len(player_ids):
        raise AppError("DUPLICATE_PLAYERS", "Игрок указан в составе несколько раз")
    if sum(1 for _, _, is_goalkeeper in players if is_goalkeeper) != 1:
        raise AppError("GOALKEEPER_REQUIRED", "В составе должен быть ровно один вратарь")

    on = _match_date(match)
    for player_id, _, _ in players:
        if not await _is_in_team_on(session, player_id, team_id, on):
            raise AppError("PLAYER_NOT_IN_TEAM", "Игрок не состоит в команде на дату матча")

    # Через ORM: PK состава — (match_id, player_id), поэтому повторная вставка того же игрока
    # не должна конфликтовать в identity map сессии.
    existing = list(
        await session.scalars(
            select(MatchLineup).where(
                MatchLineup.match_id == match_id, MatchLineup.team_id == team_id
            )
        )
    )
    for row in existing:
        await session.delete(row)
    await session.flush()

    created = [
        MatchLineup(
            match_id=match_id,
            player_id=player_id,
            team_id=team_id,
            shirt_number=shirt_number,
            is_goalkeeper=is_goalkeeper,
        )
        for player_id, shirt_number, is_goalkeeper in players
    ]
    session.add_all(created)
    await session.flush()
    await log_action(
        session,
        actor_id,
        "protocol.set_lineup",
        "match",
        match_id,
        {
            "team_id": team_id,
            "players": [
                {"player_id": player_id, "shirt_number": shirt_number, "is_goalkeeper": gk}
                for player_id, shirt_number, gk in players
            ],
        },
    )
    return created


async def set_events(
    session: AsyncSession,
    match_id: int,
    events: Sequence[EventInput],
    *,
    actor_id: int | None = None,
) -> list[MatchEvent]:
    """Полная замена событий матча (ТЗ, раздел 8).

    Игрок события — из состава своей команды; `team_id` берётся из состава. Ассистент — из той
    же команды и только для `goal`/`penalty_goal`. У `own_goal` хранится `team_id` игрока, а гол
    при подсчёте счёта идёт сопернику. Минута — от 1 до 60.
    """
    match = await get_match(session, match_id)
    _ensure_open(match)
    team_by_player = await _load_lineup_map(session, match_id)

    rows: list[MatchEvent] = []
    for event in events:
        if event.minute is not None and not (MINUTE_MIN <= event.minute <= MINUTE_MAX):
            raise AppError("VALIDATION_ERROR", "Минута события должна быть от 1 до 60")
        team_id = team_by_player.get(event.player_id)
        if team_id is None:
            raise AppError("PLAYER_NOT_IN_LINEUP", "Игрок события не входит в состав матча")
        if event.assist_player_id is not None:
            if event.type not in GOAL_EVENTS:
                raise AppError("ASSIST_NOT_ALLOWED", "Ассистент указывается только для голов")
            if event.assist_player_id == event.player_id:
                raise AppError("VALIDATION_ERROR", "Ассистент не может быть автором гола")
            if team_by_player.get(event.assist_player_id) != team_id:
                raise AppError("ASSIST_NOT_IN_TEAM", "Ассистент должен быть из той же команды")
        rows.append(
            MatchEvent(
                match_id=match_id,
                team_id=team_id,
                type=event.type,
                player_id=event.player_id,
                assist_player_id=event.assist_player_id,
                minute=event.minute,
            )
        )

    for row in await session.scalars(select(MatchEvent).where(MatchEvent.match_id == match_id)):
        await session.delete(row)
    await session.flush()
    session.add_all(rows)
    await session.flush()
    await log_action(
        session, actor_id, "protocol.set_events", "match", match_id, {"count": len(rows)}
    )
    return rows


async def set_result(
    session: AsyncSession,
    match_id: int,
    *,
    home_score: int,
    away_score: int,
    home_penalties: int | None = None,
    away_penalties: int | None = None,
    mvp_player_id: int | None = None,
    actor_id: int | None = None,
) -> Match:
    """Счёт, пенальти и MVP матча (ТЗ, 2.6).

    Установка обычного результата снимает технический результат: сыгранный матч не может быть
    одновременно техническим. Правила пенальти (в лиге не заполняются, в кубке при ничьей
    обязательны) проверяются при закрытии протокола.
    """
    match = await get_match(session, match_id)
    _ensure_open(match)
    if (
        not isinstance(home_score, int)
        or not isinstance(away_score, int)
        or home_score < 0
        or away_score < 0
    ):
        raise AppError("VALIDATION_ERROR", "Счёт должен быть неотрицательным целым числом")
    for value in (home_penalties, away_penalties):
        if value is not None and (not isinstance(value, int) or value < 0):
            raise AppError(
                "VALIDATION_ERROR", "Пенальти должны быть неотрицательными целыми числами"
            )

    match.home_score = home_score
    match.away_score = away_score
    match.home_penalties = home_penalties
    match.away_penalties = away_penalties
    match.mvp_player_id = mvp_player_id
    match.technical_result = None
    await session.flush()
    await log_action(
        session,
        actor_id,
        "protocol.set_result",
        "match",
        match_id,
        {
            "home_score": home_score,
            "away_score": away_score,
            "home_penalties": home_penalties,
            "away_penalties": away_penalties,
            "mvp_player_id": mvp_player_id,
        },
    )
    return match


async def set_technical_result(
    session: AsyncSession,
    match_id: int,
    technical_result: TechnicalResult | str | None,
    *,
    actor_id: int | None = None,
) -> Match:
    """Технический результат: счёт выставляется автоматически (ТЗ, 3.6, 2.6).

    `HOME_WIN` / `AWAY_WIN` — счёт 5:0 / 0:5, серия пенальти снимается. `BOTH_LOSE` — поле счёта
    не выражает «0 забитых, 5 пропущенных» каждой команде, результат считает таблица (`to_result`).
    `None` снимает технический результат и автосчёт.
    """
    match = await get_match(session, match_id)
    _ensure_open(match)

    if technical_result is None:
        match.technical_result = None
        match.home_score = None
        match.away_score = None
    else:
        if not isinstance(technical_result, TechnicalResult):
            try:
                technical_result = TechnicalResult(technical_result)
            except ValueError as exc:
                raise AppError("VALIDATION_ERROR", "Некорректный технический результат") from exc
        match.technical_result = technical_result
        match.home_penalties = None
        match.away_penalties = None
        if technical_result == TechnicalResult.HOME_WIN:
            match.home_score, match.away_score = TECHNICAL_WIN_SCORE, 0
        elif technical_result == TechnicalResult.AWAY_WIN:
            match.home_score, match.away_score = 0, TECHNICAL_WIN_SCORE
        else:  # BOTH_LOSE
            match.home_score = None
            match.away_score = None
    await session.flush()
    await log_action(
        session,
        actor_id,
        "protocol.set_technical_result",
        "match",
        match_id,
        {"technical_result": technical_result.value if technical_result is not None else None},
    )
    return match


def _score_from_events(match: Match, events: Sequence[MatchEvent]) -> tuple[int, int]:
    """Счёт по событиям: голы и пенальти, автогол засчитывается сопернику."""
    home_goals = away_goals = 0
    for event in events:
        if event.type in GOAL_EVENTS:
            if event.team_id == match.home_team_id:
                home_goals += 1
            else:
                away_goals += 1
        elif event.type == EventType.OWN_GOAL:
            if event.team_id == match.home_team_id:
                away_goals += 1
            else:
                home_goals += 1
    return home_goals, away_goals


async def _ensure_goalkeepers(session: AsyncSession, match: Match) -> None:
    for team_id in (match.home_team_id, match.away_team_id):
        found = await session.scalar(
            select(MatchLineup.player_id)
            .where(
                MatchLineup.match_id == match.id,
                MatchLineup.team_id == team_id,
                MatchLineup.is_goalkeeper,
            )
            .limit(1)
        )
        if found is None:
            raise AppError("GOALKEEPER_REQUIRED", "В составе каждой команды должен быть вратарь")


async def _ensure_mvp_in_lineup(session: AsyncSession, match: Match) -> None:
    if match.mvp_player_id is None:
        return
    found = await session.scalar(
        select(MatchLineup.player_id)
        .where(MatchLineup.match_id == match.id, MatchLineup.player_id == match.mvp_player_id)
        .limit(1)
    )
    if found is None:
        raise AppError("MVP_NOT_IN_LINEUP", "MVP должен входить в состав одной из команд")


async def _check_penalties(session: AsyncSession, match: Match) -> None:
    """В лиге пенальти не заполняются; в кубке и суперкубке — только при ничьей и не ничейные.

    При не-ничьём счёте серия пенальти не имеет смысла и запрещена (`PENALTIES_NOT_ALLOWED`,
    задача 4.7). При ничьей она обязательна и не может быть равной (`PENALTIES_REQUIRED`).
    """
    tournament = await session.get(Tournament, match.tournament_id)
    if tournament is not None and tournament.type == TournamentType.LEAGUE:
        if match.home_penalties is not None or match.away_penalties is not None:
            raise AppError("PENALTIES_NOT_ALLOWED", "В лиге серия пенальти не заполняется")
        return
    if match.home_score != match.away_score:
        if match.home_penalties is not None or match.away_penalties is not None:
            raise AppError(
                "PENALTIES_NOT_ALLOWED", "Серия пенальти заполняется только при ничьей"
            )
        return
    if match.home_penalties is None or match.away_penalties is None:
        raise AppError(
            "PENALTIES_REQUIRED", "При ничьей нужно указать результат серии пенальти"
        )
    if match.home_penalties == match.away_penalties:
        raise AppError("PENALTIES_REQUIRED", "Серия пенальти не может быть ничейной")


async def _ensure_events_in_lineups(
    session: AsyncSession, match: Match, events: Sequence[MatchEvent]
) -> None:
    """Игрок и ассистент каждого события должны быть в текущих составах, а команда события
    совпадать с командой игрока (ТЗ, раздел 8)."""
    if not events:
        return
    lineup = await _load_lineup_map(session, match.id)
    for event in events:
        team_id = lineup.get(event.player_id)
        if team_id is None:
            raise AppError("PLAYER_NOT_IN_LINEUP", "Игрок события не входит в состав матча")
        if event.team_id != team_id:
            raise AppError(
                "PLAYER_NOT_IN_LINEUP", "Игрок события не входит в состав этой команды"
            )
        if event.assist_player_id is not None and lineup.get(event.assist_player_id) != team_id:
            raise AppError("ASSIST_NOT_IN_TEAM", "Ассистент должен быть из той же команды")


async def _check_result(session: AsyncSession, match: Match) -> None:
    """Проверки протокола для матча с обычным результатом (ТЗ, раздел 8)."""
    if match.home_team_id is None or match.away_team_id is None:
        raise AppError("MATCH_TEAMS_UNKNOWN", "У матча не определены обе команды")
    events = list(await session.scalars(select(MatchEvent).where(MatchEvent.match_id == match.id)))
    home_goals, away_goals = _score_from_events(match, events)
    if match.home_score != home_goals or match.away_score != away_goals:
        raise AppError("SCORE_MISMATCH", "Счёт не совпадает с событиями матча")
    await _ensure_goalkeepers(session, match)
    await _ensure_events_in_lineups(session, match, events)
    await _ensure_mvp_in_lineup(session, match)
    await _check_penalties(session, match)


async def _apply_close_side_effects(
    session: AsyncSession, match: Match, actor_id: int | None
) -> None:
    """После фиксации результата: продвижение по сетке, победитель суперкубка, статус турнира."""
    tournament = await session.get(Tournament, match.tournament_id)
    if tournament is not None:
        if tournament.type == TournamentType.CUP:
            await advance_winner(session, match, actor_id=actor_id)
        elif tournament.type == TournamentType.SUPERCUP:
            await record_supercup_winner(session, match, actor_id=actor_id)
    await update_status_after_close(session, match, actor_id=actor_id)


async def _retract_before_reopen(
    session: AsyncSession, match: Match, actor_id: int | None
) -> None:
    """Перед повторным открытием отменяет продвижение по сетке и победителя суперкубка (ТЗ, 2.7)."""
    tournament = await session.get(Tournament, match.tournament_id)
    if tournament is None:
        return
    if tournament.type == TournamentType.CUP:
        await retract_winner(session, match, actor_id=actor_id)
    elif tournament.type == TournamentType.SUPERCUP:
        await retract_supercup_winner(session, match, actor_id=actor_id)


async def close_protocol(
    session: AsyncSession, match_id: int, *, actor_id: int | None = None
) -> Match:
    """Закрытие протокола: `status = finished`, `protocol_status = closed` (ТЗ, раздел 8).

    Проверки для обычного результата: счёт совпадает с событиями (автогол — сопернику), в обоих
    составах есть вратарь, MVP входит в состав, правила пенальти. При техническом результате
    составы и события необязательны. После фиксации результата выполняется продвижение по сетке
    кубка, определение победителя суперкубка и обновление статуса турнира.
    """
    match = await get_match(session, match_id)
    if match.protocol_status == ProtocolStatus.CLOSED:
        raise AppError("PROTOCOL_CLOSED", "Протокол матча уже закрыт")
    if match.status == MatchStatus.CANCELLED:
        raise AppError("MATCH_CANCELLED", "Матч отменён")

    if match.technical_result is None:
        await _check_result(session, match)

    match.status = MatchStatus.FINISHED
    match.protocol_status = ProtocolStatus.CLOSED
    await session.flush()
    await log_action(
        session,
        actor_id,
        "protocol.close",
        "match",
        match_id,
        {
            "home_score": match.home_score,
            "away_score": match.away_score,
            "technical_result": (
                match.technical_result.value if match.technical_result is not None else None
            ),
        },
    )
    await _apply_close_side_effects(session, match, actor_id)
    return match


async def reopen_protocol(
    session: AsyncSession, match_id: int, *, actor_id: int | None = None
) -> Match:
    """Повторное открытие протокола (только админ): матч снова `scheduled`, протокол `open`.

    Перед открытием отменяется продвижение по сетке кубка: если следующий матч уже сыгран —
    `NEXT_ROUND_PLAYED`. Для суперкубка снимается победитель. Статус турнира возвращается в
    `ongoing` (ТЗ, 2.7, 2.9, 2.11).
    """
    match = await get_match(session, match_id)
    if match.protocol_status != ProtocolStatus.CLOSED:
        raise AppError("PROTOCOL_NOT_CLOSED", "Протокол матча не закрыт")
    await _retract_before_reopen(session, match, actor_id)
    match.protocol_status = ProtocolStatus.OPEN
    match.status = MatchStatus.SCHEDULED
    await session.flush()
    await log_action(session, actor_id, "protocol.reopen", "match", match_id)
    await update_status_after_reopen(session, match, actor_id=actor_id)
    return match


async def assign_referee(
    session: AsyncSession, match_id: int, user_id: int, *, actor_id: int | None = None
) -> MatchReferee:
    """Назначение судьи на матч. Только пользователь с ролью `referee` (ТЗ, 4.3)."""
    match = await get_match(session, match_id)
    user = await session.get(User, user_id)
    if user is None:
        raise NotFoundError("Пользователь не найден", code="USER_NOT_FOUND")
    if user.role != UserRole.REFEREE:
        raise AppError("NOT_A_REFEREE", "Назначить судьёй можно только пользователя с ролью referee")
    if await session.get(MatchReferee, (match_id, user_id)) is not None:
        raise ConflictError("REFEREE_ALREADY_ASSIGNED", "Судья уже назначен на этот матч")

    row = MatchReferee(match_id=match.id, user_id=user_id)
    session.add(row)
    await session.flush()
    await log_action(
        session, actor_id, "protocol.assign_referee", "match", match_id, {"user_id": user_id}
    )
    return row


async def unassign_referee(
    session: AsyncSession, match_id: int, user_id: int, *, actor_id: int | None = None
) -> None:
    """Снятие судьи с матча."""
    row = await session.get(MatchReferee, (match_id, user_id))
    if row is None:
        raise NotFoundError("Судья не назначен на этот матч", code="REFEREE_NOT_ASSIGNED")
    await session.delete(row)
    await session.flush()
    await log_action(
        session, actor_id, "protocol.unassign_referee", "match", match_id, {"user_id": user_id}
    )


async def ensure_referee_assigned(session: AsyncSession, match_id: int, user_id: int) -> None:
    """Проверка для судьи: он назначен на матч (иначе 403, ТЗ, раздел 4.3)."""
    if await session.get(MatchReferee, (match_id, user_id)) is None:
        raise PermissionDeniedError("Судья не назначен на этот матч", code="NOT_ASSIGNED_REFEREE")

