"""Турнирная таблица лиги (ТЗ, разделы 3.3, 3.6). Таблица не хранится, а считается из матчей.

Расчёт разделён на чистую функцию `build_standings` (без БД) и загрузку данных `get_standings`.
"""

import math
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFoundError
from app.models import Match, Tournament, TournamentTeam
from app.models.enums import MatchStatus, TechnicalResult, TournamentType

POINTS_WIN = 3
POINTS_DRAW = 1
TECHNICAL_WIN_SCORE = 5
FORM_LENGTH = 5


@dataclass(frozen=True)
class MatchResult:
    """Результат матча с точки зрения каждой из команд.

    Для обычного матча `home_against == away_for`, но при поражении обеим командам
    каждая получает 0 забитых и 5 пропущенных, поэтому счёт хранится по каждой стороне.
    """

    home_team_id: int
    away_team_id: int
    home_for: int
    home_against: int
    away_for: int
    away_against: int
    home_points: int
    away_points: int
    sort_key: tuple = (0.0, 0, 0)


def _points_by_score(home: int, away: int) -> tuple[int, int]:
    if home > away:
        return POINTS_WIN, 0
    if home < away:
        return 0, POINTS_WIN
    return POINTS_DRAW, POINTS_DRAW


def to_result(match: Match) -> MatchResult | None:
    """Результат матча или None, если матч в таблице не учитывается.

    Технический результат (ТЗ, 3.6): 5:0 в пользу одной команды либо 0 очков, 0 забитых
    и 5 пропущенных обеим. Сохранённый в матче счёт при этом не используется.
    """
    if (
        match.status != MatchStatus.FINISHED
        or match.home_team_id is None
        or match.away_team_id is None
    ):
        return None
    sort_key = (
        match.scheduled_at.timestamp() if match.scheduled_at else math.inf,
        match.round,
        match.id or 0,
    )
    ids = (match.home_team_id, match.away_team_id)
    win = TECHNICAL_WIN_SCORE
    match match.technical_result:
        case TechnicalResult.HOME_WIN:
            return MatchResult(*ids, win, 0, 0, win, POINTS_WIN, 0, sort_key)
        case TechnicalResult.AWAY_WIN:
            return MatchResult(*ids, 0, win, win, 0, 0, POINTS_WIN, sort_key)
        case TechnicalResult.BOTH_LOSE:
            return MatchResult(*ids, 0, win, 0, win, 0, 0, sort_key)
    if match.home_score is None or match.away_score is None:
        return None
    home, away = match.home_score, match.away_score
    return MatchResult(*ids, home, away, away, home, *_points_by_score(home, away), sort_key)


@dataclass
class StandingRow:
    team_id: int
    position: int = 0
    played: int = 0
    won: int = 0
    drawn: int = 0
    lost: int = 0
    goals_for: int = 0
    goals_against: int = 0
    points: int = 0
    form: list[str] = field(default_factory=list)  # последние матчи, от старых к новым: W / D / L

    @property
    def goal_difference(self) -> int:
        return self.goals_for - self.goals_against


def _letter(points: int) -> str:
    return {POINTS_WIN: "W", POINTS_DRAW: "D"}.get(points, "L")


def _sides(result: MatchResult) -> Iterable[tuple[int, int, int, int]]:
    """(команда, забито, пропущено, очки) для обеих сторон матча."""
    yield result.home_team_id, result.home_for, result.home_against, result.home_points
    yield result.away_team_id, result.away_for, result.away_against, result.away_points


def _accumulate(team_ids: Iterable[int], results: Iterable[MatchResult]) -> dict[int, StandingRow]:
    """Считает строки таблицы только по матчам между командами из `team_ids`."""
    rows = {team_id: StandingRow(team_id) for team_id in team_ids}
    for result in sorted(results, key=lambda r: r.sort_key):
        if result.home_team_id not in rows or result.away_team_id not in rows:
            continue
        for team_id, goals_for, goals_against, points in _sides(result):
            row = rows[team_id]
            row.played += 1
            row.goals_for += goals_for
            row.goals_against += goals_against
            row.points += points
            if points == POINTS_WIN:
                row.won += 1
            elif points == POINTS_DRAW:
                row.drawn += 1
            else:
                row.lost += 1
            row.form.append(_letter(points))
    return rows


def _mini_key(row: StandingRow) -> tuple[int, int, int]:
    return row.points, row.goal_difference, row.goals_for


def _overall_key(row: StandingRow) -> tuple[int, int]:
    return row.goal_difference, row.goals_for


def _rank_tied_group(
    team_ids: list[int],
    results: Sequence[MatchResult],
    overall: dict[int, StandingRow],
    overrides: dict[int, int | None],
) -> list[int]:
    """Упорядочивает команды с равным числом очков (ТЗ, 3.3, пункты 2-5)."""
    if len(team_ids) == 1:
        return team_ids

    mini = _accumulate(team_ids, results)
    subgroups: dict[tuple[int, int, int], list[int]] = defaultdict(list)
    for team_id in team_ids:
        subgroups[_mini_key(mini[team_id])].append(team_id)

    if len(subgroups) > 1:
        # Мини-таблица разделила часть команд. Оставшиеся равными разбираются заново,
        # а мини-таблица строится только из их матчей.
        ranked: list[int] = []
        for key in sorted(subgroups, reverse=True):
            ranked += _rank_tied_group(subgroups[key], results, overall, overrides)
        return ranked

    # Личные встречи не различают команды: общая разница, забитые, затем решение админа.
    # При полном равенстве без решения админа порядок детерминирован по id.
    def final_key(team_id: int) -> tuple:
        override = overrides.get(team_id)
        return (
            tuple(-v for v in _overall_key(overall[team_id])),
            override is None,
            override or 0,
            team_id,
        )

    return sorted(team_ids, key=final_key)


def build_standings(
    team_ids: Iterable[int],
    results: Iterable[MatchResult],
    tiebreak_overrides: dict[int, int | None] | None = None,
) -> list[StandingRow]:
    """Таблица лиги: очки, мини-таблица личных встреч, разница мячей, забитые, решение админа.

    `tiebreak_overrides`: team_id -> порядковый номер (чем меньше, тем выше место).
    """
    team_ids = list(dict.fromkeys(team_ids))
    results = list(results)
    overrides = tiebreak_overrides or {}
    overall = _accumulate(team_ids, results)

    by_points: dict[int, list[int]] = defaultdict(list)
    for team_id in team_ids:
        by_points[overall[team_id].points].append(team_id)

    ordered: list[int] = []
    for points in sorted(by_points, reverse=True):
        ordered += _rank_tied_group(by_points[points], results, overall, overrides)

    rows = []
    for position, team_id in enumerate(ordered, start=1):
        row = overall[team_id]
        row.position = position
        row.form = row.form[-FORM_LENGTH:]
        rows.append(row)
    return rows


async def get_standings(session: AsyncSession, tournament_id: int) -> list[StandingRow]:
    tournament = await session.get(Tournament, tournament_id)
    if tournament is None:
        raise NotFoundError("Турнир не найден", code="TOURNAMENT_NOT_FOUND")
    if tournament.type != TournamentType.LEAGUE:
        raise AppError("NOT_A_LEAGUE", "Турнирная таблица есть только у лиги")

    participants = (
        await session.scalars(
            select(TournamentTeam).where(TournamentTeam.tournament_id == tournament_id)
        )
    ).all()
    matches = (
        await session.scalars(
            select(Match).where(
                Match.tournament_id == tournament_id, Match.status == MatchStatus.FINISHED
            )
        )
    ).all()
    results = [r for m in matches if (r := to_result(m)) is not None]
    team_ids = [p.team_id for p in participants]
    # Команда с сыгранными матчами не должна пропасть, даже если её забыли зарегистрировать
    for r in results:
        team_ids += [r.home_team_id, r.away_team_id]
    overrides = {p.team_id: p.tiebreak_override for p in participants}
    return build_standings(team_ids, results, overrides)
