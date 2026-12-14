"""Турниры (лига, кубок, суперкубок) и их участники (ТЗ, разделы 3.3–3.5, 9, 2.1).

Сервисы делают flush, но не commit: транзакцией управляет вызывающий код. Каждое изменение
пишется в аудит.
"""

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError
from app.models import Division, Match, PlayerAward, Team, Tournament, TournamentTeam
from app.models.enums import TournamentStatus, TournamentType
from app.services.audit import log_action
from app.services.seasons import get_season

DEFAULT_CUP_NAME = "Кубок специалистов"
DEFAULT_SUPERCUP_NAME = "Суперкубок"

# Отличает «аргумент не передан» от «передан None» при правке участия (например, снятие посева).
_UNSET: object = object()


async def get_tournament(session: AsyncSession, tournament_id: int) -> Tournament:
    tournament = await session.get(Tournament, tournament_id)
    if tournament is None:
        raise NotFoundError("Турнир не найден", code="TOURNAMENT_NOT_FOUND")
    return tournament


async def list_tournaments(
    session: AsyncSession,
    *,
    season_id: int | None = None,
    tournament_type: TournamentType | None = None,
    division_id: int | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[Tournament], int]:
    """Список турниров для панели админа (ТЗ, 3.3–3.5): фильтры и пагинация."""
    conditions: list = []
    if season_id is not None:
        conditions.append(Tournament.season_id == season_id)
    if tournament_type is not None:
        conditions.append(Tournament.type == tournament_type)
    if division_id is not None:
        conditions.append(Tournament.division_id == division_id)

    items = list(
        await session.scalars(
            select(Tournament)
            .where(*conditions)
            .order_by(Tournament.season_id.desc(), Tournament.id)
            .limit(limit)
            .offset(offset)
        )
    )
    total = await session.scalar(
        select(func.count()).select_from(Tournament).where(*conditions)
    )
    return items, total or 0


async def _get_division(session: AsyncSession, division_id: int) -> Division:
    division = await session.get(Division, division_id)
    if division is None:
        raise NotFoundError("Дивизион не найден", code="DIVISION_NOT_FOUND")
    return division


def _ensure_rounds(rounds_count: int) -> None:
    if rounds_count < 1:
        raise AppError("VALIDATION_ERROR", "Число кругов должно быть не меньше 1")


async def create_tournament(
    session: AsyncSession,
    season_id: int,
    tournament_type: TournamentType,
    *,
    division_id: int | None = None,
    name: str | None = None,
    rounds_count: int = 1,
    external_id: str | None = None,
    actor_id: int | None = None,
) -> Tournament:
    """Создание турнира. У лиги обязателен дивизион, у кубка и суперкубка — нет (ТЗ, 9)."""
    season = await get_season(session, season_id)
    _ensure_rounds(rounds_count)

    division: Division | None = None
    if tournament_type == TournamentType.LEAGUE:
        if division_id is None:
            raise AppError("DIVISION_REQUIRED", "Для лиги нужно указать дивизион")
        division = await _get_division(session, division_id)
        if await _find_league(session, season.id, division.id) is not None:
            raise ConflictError("LEAGUE_EXISTS", "Лига этого дивизиона в сезоне уже создана")
        name = name or division.name
    else:
        if division_id is not None:
            raise AppError("DIVISION_NOT_ALLOWED", "Дивизион указывается только у лиги")
        await _ensure_single_extra_tournament(session, season.id, tournament_type)
        name = name or (
            DEFAULT_CUP_NAME if tournament_type == TournamentType.CUP else DEFAULT_SUPERCUP_NAME
        )

    tournament = Tournament(
        season_id=season.id,
        type=tournament_type,
        division_id=division.id if division is not None else None,
        name=name,
        rounds_count=rounds_count,
        external_id=external_id,
    )
    session.add(tournament)
    await session.flush()
    await log_action(
        session,
        actor_id,
        "tournament.create",
        "tournament",
        tournament.id,
        {
            "type": tournament_type.value,
            "season_id": season.id,
            "division_id": tournament.division_id,
            "name": name,
        },
    )
    return tournament


async def _find_league(
    session: AsyncSession, season_id: int, division_id: int
) -> Tournament | None:
    return await session.scalar(
        select(Tournament).where(
            Tournament.season_id == season_id, Tournament.division_id == division_id
        )
    )


async def _ensure_single_extra_tournament(
    session: AsyncSession, season_id: int, tournament_type: TournamentType
) -> None:
    """В сезоне один кубок и один суперкубок (ТЗ, 9)."""
    existing = await session.scalar(
        select(Tournament.id).where(
            Tournament.season_id == season_id, Tournament.type == tournament_type
        )
    )
    if existing is not None:
        code = "CUP_EXISTS" if tournament_type == TournamentType.CUP else "SUPERCUP_EXISTS"
        name = "Кубок" if tournament_type == TournamentType.CUP else "Суперкубок"
        raise ConflictError(code, f"{name} в этом сезоне уже создан")


async def create_league(
    session: AsyncSession,
    season_id: int,
    *,
    division_id: int,
    name: str | None = None,
    rounds_count: int = 1,
    external_id: str | None = None,
    actor_id: int | None = None,
) -> Tournament:
    return await create_tournament(
        session,
        season_id,
        TournamentType.LEAGUE,
        division_id=division_id,
        name=name,
        rounds_count=rounds_count,
        external_id=external_id,
        actor_id=actor_id,
    )


async def create_cup(
    session: AsyncSession,
    season_id: int,
    *,
    name: str | None = None,
    rounds_count: int = 1,
    external_id: str | None = None,
    actor_id: int | None = None,
) -> Tournament:
    return await create_tournament(
        session,
        season_id,
        TournamentType.CUP,
        name=name,
        rounds_count=rounds_count,
        external_id=external_id,
        actor_id=actor_id,
    )


async def create_supercup(
    session: AsyncSession,
    season_id: int,
    *,
    name: str | None = None,
    external_id: str | None = None,
    actor_id: int | None = None,
) -> Tournament:
    return await create_tournament(
        session,
        season_id,
        TournamentType.SUPERCUP,
        name=name,
        external_id=external_id,
        actor_id=actor_id,
    )


async def update_tournament(
    session: AsyncSession,
    tournament_id: int,
    *,
    name: str | None = None,
    rounds_count: int | None = None,
    status: TournamentStatus | None = None,
    actor_id: int | None = None,
) -> Tournament:
    """Правка турнира: `name`, `rounds_count`, `status` (ТЗ, 2.1)."""
    tournament = await get_tournament(session, tournament_id)
    if rounds_count is not None:
        _ensure_rounds(rounds_count)
    diff: dict = {}
    if name is not None:
        tournament.name = name
        diff["name"] = name
    if rounds_count is not None:
        tournament.rounds_count = rounds_count
        diff["rounds_count"] = rounds_count
    if status is not None:
        tournament.status = status
        diff["status"] = status.value
    await session.flush()
    await log_action(session, actor_id, "tournament.update", "tournament", tournament.id, diff)
    return tournament


async def delete_tournament(
    session: AsyncSession, tournament_id: int, *, actor_id: int | None = None
) -> None:
    """Удаление турнира (задача 4.7). Запрещено, если есть матчи или личные награды."""
    tournament = await get_tournament(session, tournament_id)
    if (
        await session.scalar(
            select(Match.id).where(Match.tournament_id == tournament.id).limit(1)
        )
        is not None
    ):
        raise ConflictError("TOURNAMENT_NOT_EMPTY", "В турнире уже есть матчи")
    if (
        await session.scalar(
            select(PlayerAward.id).where(PlayerAward.tournament_id == tournament.id).limit(1)
        )
        is not None
    ):
        raise ConflictError("IN_USE", "Турнир упоминается в личных наградах")

    info = {
        "season_id": tournament.season_id,
        "type": tournament.type.value,
        "name": tournament.name,
    }
    await session.execute(
        delete(TournamentTeam).where(TournamentTeam.tournament_id == tournament.id)
    )
    await session.delete(tournament)
    await session.flush()
    await log_action(session, actor_id, "tournament.delete", "tournament", tournament_id, info)


# --- Участники турнира (ТЗ, 3.3, 3.4) ---------------------------------------------------------


async def get_tournament_team(
    session: AsyncSession, tournament_id: int, team_id: int
) -> TournamentTeam:
    row = await session.get(TournamentTeam, (tournament_id, team_id))
    if row is None:
        raise NotFoundError("Команда не участвует в этом турнире", code="TOURNAMENT_TEAM_NOT_FOUND")
    return row


async def _ensure_team_not_in_other_league(
    session: AsyncSession, tournament: Tournament, team_id: int
) -> None:
    """Команда не может быть в двух лигах одного сезона (ТЗ, 3.3)."""
    other = await session.scalar(
        select(TournamentTeam.tournament_id)
        .join(Tournament, Tournament.id == TournamentTeam.tournament_id)
        .where(
            Tournament.season_id == tournament.season_id,
            Tournament.type == TournamentType.LEAGUE,
            TournamentTeam.team_id == team_id,
            TournamentTeam.tournament_id != tournament.id,
        )
        .limit(1)
    )
    if other is not None:
        raise ConflictError(
            "TEAM_ALREADY_IN_LEAGUE", "Команда уже заявлена в другой лиге этого сезона"
        )


async def add_tournament_team(
    session: AsyncSession,
    tournament_id: int,
    team_id: int,
    *,
    seed: int | None = None,
    has_bye: bool = False,
    tiebreak_override: int | None = None,
    actor_id: int | None = None,
) -> TournamentTeam:
    """Добавление участника. Для лиги проверяется, что команда не в другой лиге сезона."""
    tournament = await get_tournament(session, tournament_id)
    team = await session.get(Team, team_id)
    if team is None:
        raise NotFoundError("Команда не найдена", code="TEAM_NOT_FOUND")
    if await session.get(TournamentTeam, (tournament.id, team.id)) is not None:
        raise ConflictError("TEAM_ALREADY_IN_TOURNAMENT", "Команда уже участвует в этом турнире")
    if tournament.type == TournamentType.LEAGUE:
        await _ensure_team_not_in_other_league(session, tournament, team.id)

    row = TournamentTeam(
        tournament_id=tournament.id,
        team_id=team.id,
        seed=seed,
        has_bye=has_bye,
        tiebreak_override=tiebreak_override,
    )
    session.add(row)
    await session.flush()
    await log_action(
        session,
        actor_id,
        "tournament_team.add",
        "tournament_team",
        tournament.id,
        {"team_id": team.id},
    )
    return row


async def update_tournament_team(
    session: AsyncSession,
    tournament_id: int,
    team_id: int,
    *,
    seed: object = _UNSET,
    has_bye: object = _UNSET,
    tiebreak_override: object = _UNSET,
    actor_id: int | None = None,
) -> TournamentTeam:
    """Правка участия: посев, проход без игры, ручной тай-брейк (`tiebreak_override`)."""
    row = await get_tournament_team(session, tournament_id, team_id)
    diff: dict = {"team_id": team_id}
    if seed is not _UNSET:
        row.seed = seed  # type: ignore[assignment]
        diff["seed"] = seed
    if has_bye is not _UNSET:
        row.has_bye = has_bye  # type: ignore[assignment]
        diff["has_bye"] = has_bye
    if tiebreak_override is not _UNSET:
        row.tiebreak_override = tiebreak_override  # type: ignore[assignment]
        diff["tiebreak_override"] = tiebreak_override
    await session.flush()
    await log_action(
        session, actor_id, "tournament_team.update", "tournament_team", tournament_id, diff
    )
    return row


async def remove_tournament_team(
    session: AsyncSession, tournament_id: int, team_id: int, *, actor_id: int | None = None
) -> None:
    row = await get_tournament_team(session, tournament_id, team_id)
    await session.delete(row)
    await session.flush()
    await log_action(
        session,
        actor_id,
        "tournament_team.remove",
        "tournament_team",
        tournament_id,
        {"team_id": team_id},
    )


async def add_all_league_teams_to_cup(
    session: AsyncSession, cup_id: int, *, actor_id: int | None = None
) -> list[TournamentTeam]:
    """Добавляет в кубок все команды лиг сезона (ТЗ, 3.4). Уже добавленные пропускаются."""
    cup = await get_tournament(session, cup_id)
    if cup.type != TournamentType.CUP:
        raise AppError("NOT_A_CUP", "Добавить все команды лиг можно только в кубок")

    league_team_ids = await session.scalars(
        select(TournamentTeam.team_id)
        .join(Tournament, Tournament.id == TournamentTeam.tournament_id)
        .where(
            Tournament.season_id == cup.season_id,
            Tournament.type == TournamentType.LEAGUE,
        )
        .distinct()
    )
    existing = set(
        await session.scalars(
            select(TournamentTeam.team_id).where(TournamentTeam.tournament_id == cup.id)
        )
    )
    added: list[TournamentTeam] = []
    for team_id in league_team_ids:
        if team_id in existing:
            continue
        row = TournamentTeam(tournament_id=cup.id, team_id=team_id)
        session.add(row)
        added.append(row)
    await session.flush()
    await log_action(
        session,
        actor_id,
        "tournament_team.add_league_teams",
        "tournament",
        cup.id,
        {"team_ids": [row.team_id for row in added]},
    )
    return added