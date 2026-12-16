"""Сетка Кубка специалистов (ТЗ, раздел 3.4).

Чистая логика (размер сетки, посев, места без игры, план) не знает про БД. Рядом — функции
работы с базой, как в `standings.py`: загрузка участников, приоритет мест без игры, запись
сетки в `tournament_team` и `match`, продвижение и отмена продвижения победителя.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError
from app.models import Division, Match, Season, Tournament, TournamentTeam
from app.models.enums import (
    MatchStatus,
    ProtocolStatus,
    TechnicalResult,
    TournamentStatus,
    TournamentType,
)
from app.services.audit import log_action
from app.services.schedule import get_match
from app.services.seasons import get_previous_season, get_season
from app.services.standings import get_standings
from app.services.tournaments import get_tournament, get_tournament_team

MIN_CUP_TEAMS = 2
# Лига инженеров — лига дивизиона с уровнем 1 (ТЗ, раздел 2, 3.4)
ENGINEERS_LEVEL = 1
# Команды, которых не было в прошлом сезоне, ставятся последними в своём дивизионе
UNKNOWN = 10**9


@dataclass(frozen=True)
class CupTeam:
    """Участник кубка с данными для посева."""

    team_id: int
    division_level: int  # дивизион в текущем сезоне (1 сильнее 2, 2 сильнее 3)
    prev_division_level: int | None = None  # None: команды не было в прошлом сезоне
    prev_position: int | None = None


@dataclass(frozen=True)
class PlannedMatch:
    round: int
    slot: int
    home_team_id: int | None = None
    away_team_id: int | None = None


@dataclass(frozen=True)
class BracketPlan:
    size: int
    seeds: dict[int, int]  # team_id -> номер посева (1 — сильнейший)
    byes: frozenset[int]  # команды, проходящие первый раунд без игры
    matches: list[PlannedMatch]


def bracket_size(teams_count: int) -> int:
    """P — ближайшая степень двойки, не меньше числа участников."""
    return 1 << max(teams_count - 1, 0).bit_length()


def slot_seed_order(size: int) -> list[int]:
    """Номера посева по позициям сетки: 1 — P, 2 — (P-1) и т.д.

    Позиции 2k-1 и 2k образуют пару первого раунда. Номера 1 и 2 оказываются в разных
    половинах и могут встретиться только в финале.
    """
    order = [1]
    while len(order) < size:
        total = len(order) * 2 + 1
        order = [seed for s in order for seed in (s, total - s)]
    return order


def rating_key(team: CupTeam) -> tuple[int, int, int, int]:
    """Чем меньше ключ, тем сильнее команда (ТЗ, 3.4): дивизион текущего сезона, затем
    дивизион прошлого сезона и место в нём. Новички ставятся последними в своём дивизионе."""
    return (
        team.division_level,
        team.prev_division_level if team.prev_division_level is not None else UNKNOWN,
        team.prev_position if team.prev_position is not None else UNKNOWN,
        team.team_id,
    )


def pick_bye_teams(
    participant_ids: Iterable[int], priority_ids: Sequence[int], byes_count: int
) -> list[int]:
    """Команды, проходящие без игры, в порядке приоритета.

    `priority_ids` — победитель лиги инженеров, победитель кубка, затем таблица лиги
    инженеров прошлого сезона. Дубликаты (команда выиграла и лигу, и кубок) занимают одно
    место, не участвующие в кубке команды пропускаются.
    """
    participants = set(participant_ids)
    picked: list[int] = []
    for team_id in priority_ids:
        if len(picked) == byes_count:
            break
        if team_id in participants and team_id not in picked:
            picked.append(team_id)
    return picked


def plan_bracket(teams: Sequence[CupTeam], priority_ids: Sequence[int] = ()) -> BracketPlan:
    if len(teams) < MIN_CUP_TEAMS:
        raise AppError("NOT_ENOUGH_TEAMS", "Для кубка нужно не меньше двух команд")
    if len({t.team_id for t in teams}) != len(teams):
        raise AppError("DUPLICATE_TEAMS", "Команда указана в кубке несколько раз")

    size = bracket_size(len(teams))
    byes_count = size - len(teams)
    by_id = {t.team_id: t for t in teams}
    bye_ids = pick_bye_teams(by_id, priority_ids, byes_count)
    # Если приоритетного списка не хватает (например, нет прошлого сезона), остальные
    # места без игры получают сильнейшие по посеву команды.
    for team in sorted(teams, key=rating_key):
        if len(bye_ids) == byes_count:
            break
        if team.team_id not in bye_ids:
            bye_ids.append(team.team_id)

    # Команды без игры получают верхние номера посева, внутри групп — по рейтингу силы
    ordered = sorted((by_id[i] for i in bye_ids), key=rating_key) + sorted(
        (t for t in teams if t.team_id not in bye_ids), key=rating_key
    )
    seeds = {team.team_id: number for number, team in enumerate(ordered, start=1)}
    team_by_seed = {number: team_id for team_id, number in seeds.items()}

    positions = slot_seed_order(size)
    matches: list[PlannedMatch] = []
    # Первый раунд. Пары, где соперника нет (номер посева > N), не играются:
    # команда сразу попадает в слот второго раунда.
    second_round: dict[int, dict[str, int | None]] = {}
    for slot in range(1, size // 2 + 1):
        home = team_by_seed.get(positions[2 * slot - 2])
        away = team_by_seed.get(positions[2 * slot - 1])
        if home is not None and away is not None:
            matches.append(PlannedMatch(1, slot, home, away))
        else:
            target = second_round.setdefault((slot + 1) // 2, {})
            target["home" if slot % 2 else "away"] = home if home is not None else away

    rounds_total = size.bit_length() - 1
    for round_number in range(2, rounds_total + 1):
        for slot in range(1, size // 2**round_number + 1):
            placed = second_round.get(slot, {}) if round_number == 2 else {}
            matches.append(
                PlannedMatch(round_number, slot, placed.get("home"), placed.get("away"))
            )
    return BracketPlan(size, seeds, frozenset(bye_ids), matches)


# --- Работа с БД (ТЗ, 3.4) --------------------------------------------------------------------


async def load_cup_teams(session: AsyncSession, cup_id: int) -> list[CupTeam]:
    """Участники кубка с данными для посева.

    Дивизион текущего сезона берётся из лиги команды, дивизион и место прошлого сезона — из
    таблицы Лиги прошлого сезона (`get_previous_season` + `get_standings`). Команда без лиги в
    текущем сезоне считается слабейшей (UNKNOWN).
    """
    cup = await get_tournament(session, cup_id)
    if cup.type != TournamentType.CUP:
        raise AppError("NOT_A_CUP", "Сетка строится только для кубка")
    season = await get_season(session, cup.season_id)

    participant_ids = list(
        await session.scalars(
            select(TournamentTeam.team_id).where(TournamentTeam.tournament_id == cup.id)
        )
    )
    current_levels = {
        team_id: level
        for team_id, level in await session.execute(
            select(TournamentTeam.team_id, Division.level)
            .join(Tournament, Tournament.id == TournamentTeam.tournament_id)
            .join(Division, Division.id == Tournament.division_id)
            .where(
                Tournament.season_id == season.id,
                Tournament.type == TournamentType.LEAGUE,
                TournamentTeam.team_id.in_(participant_ids),
            )
        )
    }

    previous = await get_previous_season(session, season)
    previous_places: dict[int, tuple[int, int]] = {}
    if previous is not None:
        leagues = list(
            await session.scalars(
                select(Tournament).where(
                    Tournament.season_id == previous.id,
                    Tournament.type == TournamentType.LEAGUE,
                )
            )
        )
        for league in leagues:
            division = await session.get(Division, league.division_id)
            for row in await get_standings(session, league.id):
                previous_places[row.team_id] = (division.level, row.position)

    teams: list[CupTeam] = []
    for team_id in participant_ids:
        place = previous_places.get(team_id)
        teams.append(
            CupTeam(
                team_id,
                current_levels.get(team_id, UNKNOWN),
                place[0] if place else None,
                place[1] if place else None,
            )
        )
    return teams


async def bye_priority(session: AsyncSession, season: Season) -> list[int]:
    """Приоритет мест без игры прошлого сезона (ТЗ, 3.4).

    Победитель Лиги инженеров, победитель Кубка специалистов, затем итоговая таблица Лиги
    инженеров. Если прошлого сезона или лиги дивизиона 1 нет — список пустой или короче.
    """
    previous = await get_previous_season(session, season)
    if previous is None:
        return []
    engineers = await session.scalar(
        select(Tournament)
        .join(Division, Division.id == Tournament.division_id)
        .where(
            Tournament.season_id == previous.id,
            Tournament.type == TournamentType.LEAGUE,
            Division.level == ENGINEERS_LEVEL,
        )
    )
    cup = await session.scalar(
        select(Tournament).where(
            Tournament.season_id == previous.id, Tournament.type == TournamentType.CUP
        )
    )
    priority: list[int] = []
    if engineers is not None and engineers.winner_team_id is not None:
        priority.append(engineers.winner_team_id)
    if cup is not None and cup.winner_team_id is not None:
        priority.append(cup.winner_team_id)
    if engineers is not None:
        priority += [row.team_id for row in await get_standings(session, engineers.id)]
    return priority


async def _bracket_locked(session: AsyncSession, tournament_id: int) -> bool:
    """Первый раунд уже начался: есть сыгранный или закрытый матч первого раунда."""
    found = await session.scalar(
        select(Match.id)
        .where(
            Match.tournament_id == tournament_id,
            Match.round == 1,
            (Match.status == MatchStatus.FINISHED)
            | (Match.protocol_status == ProtocolStatus.CLOSED),
        )
        .limit(1)
    )
    return found is not None


async def generate_bracket(
    session: AsyncSession, cup_id: int, *, actor_id: int | None = None
) -> BracketPlan:
    """Формирует сетку кубка в БД: посев, места без игры и матчи с `bracket_slot` (ТЗ, 3.4).

    Повторная генерация разрешена, пока не сыгран ни один матч первого раунда (`BRACKET_LOCKED`):
    прежние матчи удаляются, `tournament_team.seed`/`has_bye` пересчитываются.
    """
    cup = await get_tournament(session, cup_id)
    if cup.type != TournamentType.CUP:
        raise AppError("NOT_A_CUP", "Сетка строится только для кубка")
    if await _bracket_locked(session, cup.id):
        raise ConflictError("BRACKET_LOCKED", "Первый раунд уже начался")

    for match in await session.scalars(select(Match).where(Match.tournament_id == cup.id)):
        await session.delete(match)
    await session.flush()

    season = await get_season(session, cup.season_id)
    teams = await load_cup_teams(session, cup.id)
    plan = plan_bracket(teams, await bye_priority(session, season))

    for row in await session.scalars(
        select(TournamentTeam).where(TournamentTeam.tournament_id == cup.id)
    ):
        row.seed = plan.seeds.get(row.team_id)
        row.has_bye = row.team_id in plan.byes

    for planned in plan.matches:
        session.add(
            Match(
                tournament_id=cup.id,
                round=planned.round,
                bracket_slot=planned.slot,
                home_team_id=planned.home_team_id,
                away_team_id=planned.away_team_id,
                status=MatchStatus.SCHEDULED,
            )
        )
    await session.flush()
    await log_action(
        session,
        actor_id,
        "bracket.generate",
        "tournament",
        cup.id,
        {"teams": len(teams), "matches": len(plan.matches), "byes": len(plan.byes)},
    )
    return plan


async def update_bracket_slot(
    session: AsyncSession,
    match_id: int,
    home_team_id: int | None,
    away_team_id: int | None,
    *,
    actor_id: int | None = None,
) -> Match:
    """Ручная правка пары в сетке кубка до начала первого раунда (ТЗ, 3.4)."""
    match = await get_match(session, match_id)
    tournament = await session.get(Tournament, match.tournament_id)
    if tournament is None or tournament.type != TournamentType.CUP or match.bracket_slot is None:
        raise AppError("NOT_A_BRACKET_MATCH", "Матч не входит в сетку кубка")
    if await _bracket_locked(session, tournament.id):
        raise ConflictError("BRACKET_LOCKED", "Первый раунд уже начался")
    if home_team_id is not None and home_team_id == away_team_id:
        raise AppError("VALIDATION_ERROR", "Команды в паре должны различаться")
    for team_id in (home_team_id, away_team_id):
        if team_id is not None:
            await get_tournament_team(session, tournament.id, team_id)

    match.home_team_id = home_team_id
    match.away_team_id = away_team_id
    await session.flush()
    await log_action(
        session,
        actor_id,
        "bracket.update_slot",
        "match",
        match.id,
        {"home_team_id": home_team_id, "away_team_id": away_team_id},
    )
    return match


# --- Продвижение победителя (ТЗ, 3.4, 3.6) ----------------------------------------------------


def match_winner(match: Match) -> int | None:
    """Победитель матча: по счёту, при ничьей по пенальти, при техническом результате по нему.

    Матч со статусом `cancelled`, в котором осталась одна команда, — проход «без игры»: дальше
    идёт эта команда (задача 4.5), поэтому победитель кубка с финалом «без игры» определяется.
    `both_lose` и несыгранный матч (без счёта и без технического результата) — никто не проходит.
    """
    home, away = match.home_team_id, match.away_team_id
    if match.status == MatchStatus.CANCELLED:
        # Проход «без игры»: матч отменён, одна команда продвинута; две команды (отмена вручную)
        # победителя не дают.
        return home if away is None else away if home is None else None
    if home is None or away is None:
        return None
    match match.technical_result:
        case TechnicalResult.HOME_WIN:
            return home
        case TechnicalResult.AWAY_WIN:
            return away
        case TechnicalResult.BOTH_LOSE:
            return None
    if match.home_score is None or match.away_score is None:
        return None
    if match.home_score > match.away_score:
        return home
    if match.home_score < match.away_score:
        return away
    if match.home_penalties is not None and match.away_penalties is not None:
        return home if match.home_penalties > match.away_penalties else away
    return None


async def _find_bracket_match(
    session: AsyncSession, tournament_id: int, round_number: int, slot: int
) -> Match | None:
    return await session.scalar(
        select(Match).where(
            Match.tournament_id == tournament_id,
            Match.round == round_number,
            Match.bracket_slot == slot,
        )
    )


async def _feeder_resolved(
    session: AsyncSession, tournament_id: int, round_number: int, slot: int
) -> bool:
    """Сторона слота больше не наполнится: матч предыдущего раунда решён или его нет (проход без игры)."""
    match = await _find_bracket_match(session, tournament_id, round_number, slot)
    if match is None:
        return True
    return match.status in (MatchStatus.FINISHED, MatchStatus.CANCELLED)


async def advance_winner(
    session: AsyncSession, match: Match, *, actor_id: int | None = None
) -> None:
    """Продвижение победителя по сетке кубка (ТЗ, 3.4, 3.6). Вызывается из `close_protocol`.

    Матч без слота сетки (например, созданный вручную вне кубка) продвижения не запускает.
    """
    if match.bracket_slot is None:
        return
    tournament = await session.get(Tournament, match.tournament_id)
    if tournament is None or tournament.type != TournamentType.CUP:
        return
    await _place(session, tournament, match, match_winner(match), actor_id)


async def _place(
    session: AsyncSession,
    tournament: Tournament,
    match: Match,
    winner: int | None,
    actor_id: int | None,
) -> None:
    """Ставит победителя в слот `ceil(s/2)` следующего раунда или объявляет победителя турнира."""
    next_round, next_slot = match.round + 1, (match.bracket_slot + 1) // 2
    next_match = await _find_bracket_match(session, tournament.id, next_round, next_slot)
    if next_match is None:
        # Финал: победитель становится победителем турнира.
        if winner is not None:
            tournament.winner_team_id = winner
        tournament.status = TournamentStatus.FINISHED
        await session.flush()
        await log_action(
            session,
            actor_id,
            "bracket.finalize",
            "tournament",
            tournament.id,
            {"winner_team_id": tournament.winner_team_id},
        )
        return

    if winner is not None:
        if match.bracket_slot % 2:
            next_match.home_team_id = winner  # нечётный слот — на позицию хозяев
        else:
            next_match.away_team_id = winner
    await session.flush()
    await _resolve_walkover(session, tournament, next_match, actor_id)


async def _resolve_walkover(
    session: AsyncSession, tournament: Tournament, match: Match, actor_id: int | None
) -> None:
    """Матч проходит без игры, когда обе пары предыдущего раунда решены (ТЗ, 3.6).

    `both_lose` в паре оставляет слот пустым; команда соперника по следующему раунду проходит
    без игры — матч получает статус `cancelled`, а команда продвигается дальше той же функцией.
    """
    if match.round <= 1 or match.status == MatchStatus.CANCELLED:
        return
    for slot in (2 * match.bracket_slot - 1, 2 * match.bracket_slot):
        if not await _feeder_resolved(session, tournament.id, match.round - 1, slot):
            return  # хотя бы одна пара ещё не решена
    teams = [t for t in (match.home_team_id, match.away_team_id) if t is not None]
    if len(teams) == 2:
        return  # обычный матч

    match.status = MatchStatus.CANCELLED
    await session.flush()
    await log_action(
        session,
        actor_id,
        "bracket.walkover",
        "match",
        match.id,
        {"team_id": teams[0] if teams else None},
    )
    if teams:
        await _place(session, tournament, match, teams[0], actor_id)


async def retract_winner(
    session: AsyncSession, match: Match, *, actor_id: int | None = None
) -> None:
    """Отмена продвижения при повторном открытии протокола (ТЗ, 2.7, 2.9).

    Если следующий матч уже закрыт — `NEXT_ROUND_PLAYED`. Иначе слот следующего раунда
    очищается, а если следующий матч был проходом «без игры» (`cancelled`, одна команда),
    его возврат в `scheduled` запускает ту же отмену дальше по цепочке: очищается слот
    следующего раунда и снимается победитель турнира, если цепочка дошла до финала.
    """
    if match.bracket_slot is None:
        return
    tournament = await session.get(Tournament, match.tournament_id)
    if tournament is None or tournament.type != TournamentType.CUP:
        return
    next_round, next_slot = match.round + 1, (match.bracket_slot + 1) // 2
    next_match = await _find_bracket_match(session, tournament.id, next_round, next_slot)
    if next_match is None:
        tournament.winner_team_id = None
        if tournament.status == TournamentStatus.FINISHED:
            tournament.status = TournamentStatus.ONGOING
        await session.flush()
        return
    if next_match.protocol_status == ProtocolStatus.CLOSED:
        raise ConflictError("NEXT_ROUND_PLAYED", "Следующий матч сетки уже сыгран")

    was_walkover = next_match.status == MatchStatus.CANCELLED
    if match.bracket_slot % 2:
        next_match.home_team_id = None
    else:
        next_match.away_team_id = None
    if was_walkover:
        next_match.status = MatchStatus.SCHEDULED
    await session.flush()
    await log_action(session, actor_id, "bracket.retract", "match", next_match.id, {})

    if was_walkover:
        # Проход «без игры» стал обычным матчем `scheduled`: команда была продвинута дальше,
        # поэтому откатываем и это продвижение — вплоть до снятия победителя турнира.
        await retract_winner(session, next_match, actor_id=actor_id)

