"""Сетка Кубка специалистов: чистая логика без БД (ТЗ, раздел 3.4)."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from app.core.errors import AppError

MIN_CUP_TEAMS = 2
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
