"""Расписание лиги: круговая система и правка матчей (ТЗ, разделы 3.7, 8).

Сервисы делают flush, но не commit: транзакцией управляет вызывающий код. Каждое изменение
пишется в аудит. `round_robin` — чистая функция без БД, её можно проверить без базы.

Матчи, созданные генерацией, ещё не сыграны. Правка, перенос и отмена запрещены для матчей
с закрытым протоколом (`PROTOCOL_CLOSED`).
"""

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AppError, ConflictError, NotFoundError
from app.models import Match, MatchEvent, MatchLineup, MatchReferee, Tournament, TournamentTeam
from app.models.enums import MatchStatus, ProtocolStatus, TournamentStatus, TournamentType
from app.services.audit import log_action
from app.services.catalog import get_venue
from app.services.tournaments import get_tournament, get_tournament_team

DEFAULT_INTERVAL_DAYS = 7

# Отличает «аргумент не передан» от «передан None» при правке матча (например, снятие площадки).
_UNSET: object = object()


def match_date(match: Match) -> date:
    """Дата матча в часовом поясе лиги (ТЗ, 3.7). Без даты — сегодняшняя.

    «Дата матча» нужна там, где проверяется членство игрока на момент матча: состав на матч
    (`protocol.set_lineup`) и заявка команды на дату матча (`queries.get_match_team_squad`).
    Общая для обоих сервисов, чтобы правило считалось одинаково.
    """
    if match.scheduled_at is None:
        return date.today()
    return match.scheduled_at.astimezone(ZoneInfo(settings.timezone)).date()


def round_robin(
    team_ids: Sequence[int], rounds_count: int = 1
) -> list[tuple[int, int, int]]:
    """Круговое расписание по методу кругов (ТЗ, 3.7).

    Возвращает список матчей `(round, home_team_id, away_team_id)`. Тур — матчи, в которых
    каждая команда играет не больше одного раза. При нечётном числе команд добавляется
    фиктивная команда: её пара означает выходной и в результат не попадает. Хозяева
    чередуются, во втором круге команды меняются местами.
    """
    ids: list[int | None] = list(team_ids)
    if len(ids) < 2:
        raise AppError("NOT_ENOUGH_TEAMS", "Для расписания нужно не меньше двух команд")
    if rounds_count < 1:
        raise AppError("VALIDATION_ERROR", "Число кругов должно быть не меньше 1")
    if len(ids) % 2:
        ids.append(None)  # фиктивная команда: у её соперника выходной

    n = len(ids)
    base_rounds = n - 1

    # Первый круг: соперники и то, кто играет дома.
    circle: list[list[tuple[int, int]]] = []
    order = list(ids)
    for r in range(base_rounds):
        pairs: list[tuple[int, int]] = []
        for i in range(n // 2):
            first, second = order[i], order[n - 1 - i]
            if first is None or second is None:
                continue  # выходной
            home, away = (first, second) if (r + i) % 2 == 0 else (second, first)
            pairs.append((home, away))
        circle.append(pairs)
        # Первая команда стоит на месте, остальные вращаются по кругу.
        order = [order[0], order[-1], *order[1:-1]]

    matches: list[tuple[int, int, int]] = []
    number = 0
    for circle_index in range(rounds_count):
        swap = circle_index % 2 == 1  # во втором круге команды меняются местами
        for pairs in circle:
            number += 1
            for home, away in pairs:
                if swap:
                    home, away = away, home
                matches.append((number, home, away))
    return matches


async def get_match(session: AsyncSession, match_id: int) -> Match:
    match = await session.get(Match, match_id)
    if match is None:
        raise NotFoundError("Матч не найден", code="MATCH_NOT_FOUND")
    return match


async def create_match(
    session: AsyncSession,
    *,
    tournament_id: int,
    round: int,
    home_team_id: int | None = None,
    away_team_id: int | None = None,
    scheduled_at: datetime | None = None,
    venue_id: int | None = None,
    external_id: str | None = None,
    actor_id: int | None = None,
) -> Match:
    """Ручное создание матча админом (ТЗ, 3.7; задача 4.7).

    Турнир и тур обязательны. Команды необязательны (в кубке соперник может быть ещё
    неизвестен), но если указаны — должны участвовать в турнире и различаться.
    """
    tournament = await get_tournament(session, tournament_id)
    if not isinstance(round, int) or round < 1:
        raise AppError("VALIDATION_ERROR", "Тур должен быть не меньше 1")
    if home_team_id is not None and home_team_id == away_team_id:
        raise AppError("VALIDATION_ERROR", "Команды в матче должны различаться")
    for team_id in (home_team_id, away_team_id):
        if team_id is not None:
            await get_tournament_team(session, tournament.id, team_id)
    if venue_id is not None:
        await get_venue(session, venue_id)
    if scheduled_at is not None and not isinstance(scheduled_at, datetime):
        raise AppError("VALIDATION_ERROR", "Дата матча указана неверно")

    match = Match(
        tournament_id=tournament.id,
        round=round,
        home_team_id=home_team_id,
        away_team_id=away_team_id,
        scheduled_at=scheduled_at,
        venue_id=venue_id,
        status=MatchStatus.SCHEDULED,
        external_id=external_id,
    )
    session.add(match)
    await session.flush()
    await log_action(
        session,
        actor_id,
        "match.create",
        "match",
        match.id,
        {
            "tournament_id": tournament.id,
            "round": round,
            "home_team_id": home_team_id,
            "away_team_id": away_team_id,
        },
    )
    return match


def _ensure_protocol_open(match: Match) -> None:
    """Правка матча возможна, пока протокол не закрыт (ТЗ, раздел 8)."""
    if match.protocol_status == ProtocolStatus.CLOSED:
        raise AppError("PROTOCOL_CLOSED", "Протокол матча закрыт")


async def generate_league_schedule(
    session: AsyncSession,
    tournament_id: int,
    *,
    start_at: datetime | None = None,
    interval_days: int = DEFAULT_INTERVAL_DAYS,
    replace: bool = False,
    actor_id: int | None = None,
) -> list[Match]:
    """Формирует расписание лиги по методу кругов (ТЗ, 3.7).

    Создаёт матчи в статусе `scheduled`. Если у турнира уже есть матчи — `SCHEDULE_EXISTS`;
    при `replace=True` старое расписание удаляется, но только пока не сыграно ни одного матча.
    `start_at` — дата и время первого тура; если не указан, матчи создаются без даты.
    Тур `r` начинается через `(r - 1) * interval_days` дней после `start_at`.
    """
    tournament = await get_tournament(session, tournament_id)
    if tournament.type != TournamentType.LEAGUE:
        raise AppError("NOT_A_LEAGUE", "Расписание круговой системы строится только для лиги")

    existing = list(
        await session.scalars(select(Match).where(Match.tournament_id == tournament_id))
    )
    if existing:
        if not replace:
            raise ConflictError("SCHEDULE_EXISTS", "Расписание турнира уже сформировано")
        if any(
            match.status == MatchStatus.FINISHED or match.protocol_status == ProtocolStatus.CLOSED
            for match in existing
        ):
            raise ConflictError("SCHEDULE_EXISTS", "Нельзя пересоздать: есть сыгранные матчи")
        for match in existing:
            await session.delete(match)
        await session.flush()

    team_ids = list(
        await session.scalars(
            select(TournamentTeam.team_id)
            .where(TournamentTeam.tournament_id == tournament_id)
            .order_by(TournamentTeam.team_id)
        )
    )
    plan = round_robin(team_ids, tournament.rounds_count)

    created: list[Match] = []
    for number, home_id, away_id in plan:
        scheduled_at = (
            start_at + timedelta(days=(number - 1) * interval_days) if start_at else None
        )
        match = Match(
            tournament_id=tournament_id,
            round=number,
            home_team_id=home_id,
            away_team_id=away_id,
            scheduled_at=scheduled_at,
            status=MatchStatus.SCHEDULED,
        )
        session.add(match)
        created.append(match)
    await session.flush()
    await log_action(
        session,
        actor_id,
        "schedule.generate",
        "tournament",
        tournament_id,
        {
            "matches": len(created),
            "rounds": created[-1].round if created else 0,
            "replace": replace,
        },
    )
    return created


async def update_match(
    session: AsyncSession,
    match_id: int,
    *,
    scheduled_at: object = _UNSET,
    venue_id: object = _UNSET,
    round: object = _UNSET,
    actor_id: int | None = None,
) -> Match:
    """Правка матча админом: дата, площадка, тур (ТЗ, 3.7). `None` очищает значение."""
    match = await get_match(session, match_id)
    _ensure_protocol_open(match)
    diff: dict = {}
    if scheduled_at is not _UNSET:
        if scheduled_at is not None and not isinstance(scheduled_at, datetime):
            raise AppError("VALIDATION_ERROR", "Дата матча указана неверно")
        match.scheduled_at = scheduled_at  # type: ignore[assignment]
        diff["scheduled_at"] = scheduled_at.isoformat() if scheduled_at else None
    if venue_id is not _UNSET:
        if venue_id is not None:
            await get_venue(session, venue_id)  # type: ignore[arg-type]
        match.venue_id = venue_id  # type: ignore[assignment]
        diff["venue_id"] = venue_id
    if round is not _UNSET:
        if not isinstance(round, int) or round < 1:
            raise AppError("VALIDATION_ERROR", "Тур должен быть не меньше 1")
        match.round = round
        diff["round"] = round
    await session.flush()
    if diff:
        await log_action(session, actor_id, "match.update", "match", match.id, diff)
    return match


async def postpone_match(
    session: AsyncSession,
    match_id: int,
    new_scheduled_at: datetime | None = None,
    *,
    actor_id: int | None = None,
) -> Match:
    """Перенос матча: статус `postponed`, при указании — новая дата (ТЗ, 3.7)."""
    match = await get_match(session, match_id)
    _ensure_protocol_open(match)
    match.status = MatchStatus.POSTPONED
    if new_scheduled_at is not None:
        match.scheduled_at = new_scheduled_at
    await session.flush()
    await log_action(
        session,
        actor_id,
        "match.postpone",
        "match",
        match.id,
        {"scheduled_at": new_scheduled_at.isoformat() if new_scheduled_at else None},
    )
    return match


async def cancel_match(
    session: AsyncSession, match_id: int, *, actor_id: int | None = None
) -> Match:
    """Отмена матча: статус `cancelled` (ТЗ, 3.7)."""
    match = await get_match(session, match_id)
    _ensure_protocol_open(match)
    match.status = MatchStatus.CANCELLED
    await session.flush()
    await log_action(session, actor_id, "match.cancel", "match", match.id)
    return match


async def delete_match(
    session: AsyncSession, match_id: int, *, actor_id: int | None = None
) -> None:
    """Удаление матча (ТЗ, 3.7; задача 3.8). Только пустой запланированный матч.

    Нельзя удалить матч с закрытым протоколом (`PROTOCOL_CLOSED`), матч завершённого турнира
    (`TOURNAMENT_FINISHED`) и матч сетки кубка, когда первый раунд уже начался
    (`BRACKET_LOCKED`). Составы, события и назначения судей удаляются каскадом БД (ТЗ, 9).
    """
    match = await get_match(session, match_id)
    _ensure_protocol_open(match)
    tournament = await session.get(Tournament, match.tournament_id)
    if tournament is None:
        raise NotFoundError("Турнир не найден", code="TOURNAMENT_NOT_FOUND")
    if tournament.status == TournamentStatus.FINISHED:
        raise ConflictError("TOURNAMENT_FINISHED", "Турнир уже завершён: матч удалить нельзя")
    if tournament.type == TournamentType.CUP and match.bracket_slot is not None:
        # Отложенный импорт: bracket импортирует schedule (get_match).
        from app.services.bracket import _bracket_locked

        if await _bracket_locked(session, tournament.id):
            raise ConflictError("BRACKET_LOCKED", "Первый раунд уже начался")

    info = {
        "tournament_id": match.tournament_id,
        "round": match.round,
        "bracket_slot": match.bracket_slot,
        "home_team_id": match.home_team_id,
        "away_team_id": match.away_team_id,
        "status": match.status.value,
    }
    # Составы, события и судьи удаляются каскадом БД (ТЗ, 9); явное удаление не зависит от того,
    # включён ли каскад в конкретной БД.
    await session.execute(delete(MatchLineup).where(MatchLineup.match_id == match.id))
    await session.execute(delete(MatchEvent).where(MatchEvent.match_id == match.id))
    await session.execute(delete(MatchReferee).where(MatchReferee.match_id == match.id))
    await session.delete(match)
    await session.flush()
    await log_action(session, actor_id, "match.delete", "match", match_id, info)
