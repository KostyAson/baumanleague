"""Замер производительности публичных эндпоинтов (ТЗ, раздел 11, задача 3.7).

Последовательно вызывает публичные эндпоинты API несколько раз и считает p50/p95/max. Цель из ТЗ —
p95 меньше 300 мс. По умолчанию запросы идут на запущенный сервер (`--base-url`, по умолчанию
`http://127.0.0.1:8000`); с флагом `--in-process` — напрямую в приложение через ASGI (без сети).

Идентификаторы для путей берутся из БД, поэтому сначала нужен `python -m scripts.perf_seed`.

Запуск:
    python -m scripts.perf_check --iterations 20
"""

import argparse
import asyncio
import time
from dataclasses import dataclass

from sqlalchemy import func, select

from app.core.db import SessionLocal, engine
from app.models import Match, MatchLineup, Player, Season, Team, Tournament
from app.models.enums import MatchStatus, TournamentStatus, TournamentType

TARGET_MS = 300.0
DEFAULT_ITERATIONS = 20
API_PREFIX = "/api/v1"


@dataclass(frozen=True)
class Case:
    """Один замеряемый запрос: понятное имя и путь."""

    name: str
    path: str


async def _discover() -> list[Case]:
    """Подбирает реальные идентификаторы из БД, чтобы пути были валидны на данных perf_seed."""
    async with SessionLocal() as session:
        season = await session.scalar(select(Season).where(Season.is_current))
        if season is None:
            season = await session.scalar(
                select(Season).order_by(Season.start_date.desc(), Season.id.desc())
            )
        league = await session.scalar(
            select(Tournament)
            .where(
                Tournament.type == TournamentType.LEAGUE,
                Tournament.status == TournamentStatus.FINISHED,
            )
            .order_by(Tournament.id.desc())
        )
        cup = await session.scalar(
            select(Tournament)
            .where(Tournament.type == TournamentType.CUP)
            .order_by(Tournament.id.desc())
        )
        match = await session.scalar(
            select(Match)
            .where(
                Match.status == MatchStatus.FINISHED,
                Match.home_team_id.is_not(None),
                Match.away_team_id.is_not(None),
            )
            .order_by(Match.id.desc())
        )
        team = await session.scalar(select(Team).order_by(Team.id))
        player_id = await session.scalar(
            select(Player.id)
            .join(MatchLineup, MatchLineup.player_id == Player.id)
            .group_by(Player.id)
            .order_by(func.count().desc(), Player.id)
            .limit(1)
        )

    if None in (season, league, cup, match, team, player_id):
        raise SystemExit("В БД нет данных для замера — сначала запустите `python -m scripts.perf_seed`")

    return [
        Case("health", f"{API_PREFIX}/health"),
        Case("home", f"{API_PREFIX}/home"),
        Case("seasons", f"{API_PREFIX}/seasons"),
        Case("season detail", f"{API_PREFIX}/seasons/{season.id}"),
        Case("tournament detail", f"{API_PREFIX}/tournaments/{league.id}"),
        Case("standings", f"{API_PREFIX}/tournaments/{league.id}/standings"),
        Case("bracket", f"{API_PREFIX}/tournaments/{cup.id}/bracket"),
        Case("tournament stats", f"{API_PREFIX}/tournaments/{league.id}/stats"),
        Case("matches", f"{API_PREFIX}/matches"),
        Case(
            "matches filtered",
            f"{API_PREFIX}/matches?season={season.id}&status=finished&limit=50",
        ),
        Case("match detail", f"{API_PREFIX}/matches/{match.id}"),
        Case("teams", f"{API_PREFIX}/teams"),
        Case("team detail", f"{API_PREFIX}/teams/{team.id}"),
        Case("team squad", f"{API_PREFIX}/teams/{team.id}/squad"),
        Case("team matches", f"{API_PREFIX}/teams/{team.id}/matches"),
        Case("players", f"{API_PREFIX}/players"),
        Case("player detail", f"{API_PREFIX}/players/{player_id}"),
        Case("player stats", f"{API_PREFIX}/players/{player_id}/stats"),
        Case("player matches", f"{API_PREFIX}/players/{player_id}/matches"),
        Case("player history", f"{API_PREFIX}/players/{player_id}/history"),
        Case("stats leaders", f"{API_PREFIX}/stats/leaders?metric=goals"),
    ]


def _percentile(samples: list[float], percent: float) -> float:
    """Перцентиль по выборке (ближайшее значение снизу)."""
    ordered = sorted(samples)
    if not ordered:
        return 0.0
    index = min(len(ordered) - 1, int(round(percent / 100 * (len(ordered) - 1))))
    return ordered[index]


@dataclass
class Result:
    name: str
    path: str
    count: int
    p50: float
    p95: float
    maximum: float
    status: int

    @property
    def ok(self) -> bool:
        return self.status < 400

    @property
    def verdict(self) -> str:
        if not self.ok:
            return "ОШИБКА"
        return "OK" if self.p95 <= TARGET_MS else "МЕДЛЕННО"


async def _measure(client, case: Case, iterations: int) -> Result:
    """Один прогрев и `iterations` замеров; считает p50/p95/max в миллисекундах."""
    await client.get(case.path)  # прогрев (первый запрос платит за инициализацию)
    samples: list[float] = []
    status = 0
    for _ in range(iterations):
        start = time.perf_counter()
        response = await client.get(case.path)
        samples.append((time.perf_counter() - start) * 1000)
        status = response.status_code
    return Result(
        name=case.name,
        path=case.path,
        count=iterations,
        p50=_percentile(samples, 50),
        p95=_percentile(samples, 95),
        maximum=max(samples),
        status=status,
    )


def _render(results: list[Result]) -> int:
    """Печатает таблицу замеров. Возвращает число эндпоинтов, не уложившихся в цель."""
    print(f"{'endpoint':<20} {'p50, мс':>8} {'p95, мс':>8} {'max, мс':>8} {'код':>5}  итог")
    print("-" * 60)
    over = 0
    for result in results:
        if result.verdict != "OK":
            over += 1
        print(
            f"{result.name:<20} {result.p50:>8.1f} {result.p95:>8.1f} "
            f"{result.maximum:>8.1f} {result.status:>5}  {result.verdict}"
        )
    print("-" * 60)
    print(f"Цель (ТЗ, раздел 11): p95 < {TARGET_MS:.0f} мс. Не уложилось: {over} из {len(results)}.")
    return over


def _make_client(in_process: bool, base_url: str):
    import httpx

    if in_process:
        from httpx import ASGITransport

        from app.main import app

        return httpx.AsyncClient(
            transport=ASGITransport(app=app), base_url="http://perf", timeout=300.0
        )
    return httpx.AsyncClient(base_url=base_url, timeout=300.0)


async def main() -> None:
    parser = argparse.ArgumentParser(description="Замер производительности публичных эндпоинтов")
    parser.add_argument(
        "--base-url", default="http://127.0.0.1:8000", help="адрес запущенного сервера"
    )
    parser.add_argument(
        "--in-process", action="store_true", help="мерить напрямую через ASGI, без сети"
    )
    parser.add_argument(
        "--iterations", type=int, default=DEFAULT_ITERATIONS, help="число запросов на эндпоинт"
    )
    args = parser.parse_args()

    cases = await _discover()
    print(f"Замеряю {len(cases)} эндпоинтов по {args.iterations} запросов.\n")

    results: list[Result] = []
    async with _make_client(args.in_process, args.base_url) as client:
        for case in cases:
            result = await _measure(client, case, args.iterations)
            results.append(result)
            print(
                f"  {result.name:<20} p50={result.p50:8.1f} p95={result.p95:8.1f} "
                f"max={result.maximum:8.1f} код={result.status}"
            )
    await engine.dispose()

    print()
    _render(results)


if __name__ == "__main__":
    asyncio.run(main())

