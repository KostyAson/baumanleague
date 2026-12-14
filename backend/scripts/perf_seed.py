"""Данные для замера производительности публичных запросов (ТЗ, раздел 11, задача 3.7).

Создаёт 20 сезонов (2017 весна … 2026 осень) и около 3000 матчей: прошлые сезоны доиграны
полностью (три лиги, кубок и суперкубок), текущий сезон (2026 осень) идёт — часть туров сыграна,
остальные стоят в расписании на будущее. Данные создаются через сервисы (`app/services/`), как в
`scripts/seed.py`; аккаунт судьи — прямой вставкой, потому что сервиса пользователей пока нет.

Запуск:
    python -m scripts.perf_seed --reset --yes
"""

import argparse
import asyncio
import random
import sys
from datetime import date, datetime, timedelta

from sqlalchemy import select

from app.core.db import SessionLocal, engine
from app.core.security import generate_password, hash_password
from app.models import Match, Tournament, User
from app.models.enums import MatchStatus, SeasonHalf, UserRole
from app.services import (
    bracket,
    catalog,
    protocol,
    schedule,
    seasons,
    supercup,
    teams,
    tournaments,
)
from app.services.audit import log_action
from app.services.history import create_player_award
from scripts.seed import (
    CURRENT_CUP_MATCHES,
    DIVISIONS,
    TEAM_NAMES,
    TEAMS_PER_DIVISION,
    VENUES,
    _round_start,
    _tz,
    _write_credentials,
    add_roster,
    ensure_date,
    play_cup,
    play_match,
    play_matches,
    reset_database,
)

SEASON_COUNT = 20
CURRENT_YEAR = 2026  # текущий сезон — осень 2026 (в его даты попадает «сегодня»)
CURRENT_REFEREE_MATCHES = 10


def _spec(year: int, half: SeasonHalf) -> dict:
    """Даты сезона по умолчанию: весна — февраль-июнь, осень — сентябрь-декабрь."""
    if half == SeasonHalf.SPRING:
        return dict(year=year, half=half, start_date=date(year, 2, 1), end_date=date(year, 6, 15))
    return dict(year=year, half=half, start_date=date(year, 9, 1), end_date=date(year, 12, 20))


def _season_specs(count: int) -> list[dict]:
    """`count` сезонов подряд, последний — текущий (осень 2026 с продлёнными датами).

    Последний сезон начинается в ноябре, поэтому часть туров лиг остаётся в расписании на будущее
    (нужно, чтобы публичные выборки «ближайших матчей» работали на данных).
    """
    if count < 2:
        raise SystemExit("Нужно не меньше двух сезонов")
    halves: list[tuple[int, SeasonHalf]] = []
    year, half = CURRENT_YEAR, SeasonHalf.AUTUMN
    while len(halves) < count:
        halves.append((year, half))
        if half == SeasonHalf.AUTUMN:
            half = SeasonHalf.SPRING
        else:
            half, year = SeasonHalf.AUTUMN, year - 1
    halves.reverse()
    specs = [_spec(year, half) for year, half in halves]
    # Текущий сезон: продлённые даты, чтобы расписание уходило в будущее
    specs[-1]["start_date"] = date(CURRENT_YEAR, 11, 1)
    specs[-1]["end_date"] = date(CURRENT_YEAR + 1, 5, 31)
    return specs


async def _play_current_season(session, leagues, cup, rosters, rng, season, now) -> int:
    """Текущий сезон идёт: играем туры лиг, чья дата уже наступила, и пару матчей кубка."""
    played = 0
    for league in leagues:
        matches = list(
            await session.scalars(
                select(Match)
                .where(Match.tournament_id == league.id)
                .order_by(Match.round, Match.id)
            )
        )
        for match in matches:
            if match.scheduled_at is not None and match.scheduled_at > now:
                continue  # будущий тур оставляем в расписании
            if match.home_team_id is None or match.away_team_id is None:
                continue
            await play_match(session, match, rosters, rng, has_penalties=False)
            played += 1
    played += await play_cup(session, cup, rosters, rng, season=season, limit=CURRENT_CUP_MATCHES)
    return played


async def _create_referee(session, season) -> str:
    """Судья (сервиса пользователей пока нет) и назначение на несколько ближайших матчей сезона."""
    referee_password = generate_password()
    referee = User(
        login="ref-ivanov",
        password_hash=hash_password(referee_password),
        full_name="Иванов Иван Иванович",
        role=UserRole.REFEREE,
    )
    session.add(referee)
    await session.flush()
    await log_action(
        session, None, "user.create", "user", referee.id, {"login": referee.login, "role": "referee"}
    )
    upcoming = list(
        await session.scalars(
            select(Match)
            .join(Tournament, Tournament.id == Match.tournament_id)
            .where(
                Tournament.season_id == season.id,
                Match.status == MatchStatus.SCHEDULED,
                Match.home_team_id.is_not(None),
                Match.away_team_id.is_not(None),
            )
            .order_by(Match.scheduled_at, Match.id)
            .limit(CURRENT_REFEREE_MATCHES)
        )
    )
    for match in upcoming:
        await protocol.assign_referee(session, match.id, referee.id, actor_id=None)
    return referee_password


async def _create_manual_awards(session, season, rosters, rng) -> None:
    """Немного ручных личных наград, чтобы публичные страницы отдавали и авто, и ручные награды."""
    types = [
        await catalog.create_award_type(session, name="Приз зрительских симпатий", actor_id=None),
        await catalog.create_award_type(session, name="Джентльмен лиги", actor_id=None),
    ]
    all_players = [player for roster in rosters.values() for player in roster]
    chosen = rng.sample(all_players, len(types))
    for award_type, player in zip(types, chosen, strict=True):
        await create_player_award(
            session,
            award_type_id=award_type.id,
            season_id=season.id,
            player_id=player.id,
            actor_id=None,
        )


async def seed(rng: random.Random, season_count: int) -> dict:
    """Создаёт данные для замеров через сервисы. Возвращает сводку по количеству записей."""
    async with SessionLocal() as session:
        divisions = {}
        for name, level in DIVISIONS:
            divisions[level] = await catalog.create_division(session, name=name, level=level)
        for name, address in VENUES:
            await catalog.create_venue(session, name=name, address=address, actor_id=None)

        team_levels: dict[int, int] = {}
        credentials: list[tuple[str, str, str]] = []
        names = iter(TEAM_NAMES)
        for index in range(1, TEAMS_PER_DIVISION * len(DIVISIONS) + 1):
            level = DIVISIONS[(index - 1) // TEAMS_PER_DIVISION][1]
            created = await teams.create_team(
                session, name=next(names), short_name=f"К{index:02d}", actor_id=None
            )
            team_levels[created.team.id] = level
            credentials.append(
                (created.team.name, created.credentials.login, created.credentials.password)
            )

        specs = _season_specs(season_count)
        now = datetime.now(tz=_tz())
        rosters: dict[int, list] = {}
        matches_played = 0
        current_season = None

        for position, spec in enumerate(specs):
            season = await seasons.create_season(
                session,
                year=spec["year"],
                half=spec["half"],
                start_date=spec["start_date"],
                end_date=spec["end_date"],
                actor_id=None,
            )
            current_season = season
            await seasons.open_season(session, season.id, actor_id=None)
            await seasons.create_transfer_window(
                session,
                season.id,
                starts_on=spec["start_date"],
                ends_on=spec["start_date"] + timedelta(days=45),
                actor_id=None,
            )

            if position == 0:  # составы создаём один раз, дальше их переносит open_season
                for team_id in team_levels:
                    rosters[team_id] = await add_roster(
                        session,
                        await teams.get_team(session, team_id),
                        rng,
                        joined_on=spec["start_date"],
                    )

            leagues = []
            for _, level in DIVISIONS:
                league = await tournaments.create_league(
                    session, season.id, division_id=divisions[level].id, actor_id=None
                )
                for team_id, team_level in team_levels.items():
                    if team_level == level:
                        await tournaments.add_tournament_team(
                            session, league.id, team_id, actor_id=None
                        )
                await schedule.generate_league_schedule(
                    session, league.id, start_at=_round_start(season, 1), actor_id=None
                )
                leagues.append(league)

            cup = await tournaments.create_cup(session, season.id, actor_id=None)
            await tournaments.add_all_league_teams_to_cup(session, cup.id, actor_id=None)
            await bracket.generate_bracket(session, cup.id, actor_id=None)

            if position == len(specs) - 1:  # текущий сезон идёт
                matches_played += await _play_current_season(
                    session, leagues, cup, rosters, rng, season, now
                )
            else:  # прошлый сезон доигрывается полностью
                for league in leagues:
                    matches = list(
                        await session.scalars(
                            select(Match)
                            .where(Match.tournament_id == league.id)
                            .order_by(Match.round, Match.id)
                        )
                    )
                    matches_played += await play_matches(
                        session, matches, rosters, rng, has_penalties=False
                    )
                matches_played += await play_cup(session, cup, rosters, rng, season=season)
                supercup_match = await supercup.determine_supercup_participants(
                    session, season.id, actor_id=None
                )
                await ensure_date(session, supercup_match, season, 1)
                matches_played += await play_matches(
                    session, [supercup_match], rosters, rng, has_penalties=True
                )

        await _create_manual_awards(session, current_season, rosters, rng)
        referee_password = await _create_referee(session, current_season)

        await session.commit()
        _write_credentials(credentials)

        return {
            "teams": len(team_levels),
            "players": sum(len(roster) for roster in rosters.values()),
            "seasons": len(specs),
            "matches": matches_played,
            "referee_password": referee_password,
        }


async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Наполнить БД данными для замеров производительности"
    )
    parser.add_argument("--reset", action="store_true", help="очистить БД перед заполнением")
    parser.add_argument("--yes", action="store_true", help="не спрашивать подтверждение при --reset")
    parser.add_argument("--seasons", type=int, default=SEASON_COUNT, help="сколько сезонов создать")
    args = parser.parse_args()

    if args.reset:
        if not args.yes:
            answer = input("Это удалит все данные в БД. Продолжить? [y/N]: ").strip().lower()
            if answer not in ("y", "yes", "да", "д"):
                print("Отменено.")
                return
        await reset_database()
        print("БД очищена.")

    try:
        summary = await seed(random.Random(20260101), args.seasons)
    finally:
        await engine.dispose()

    print(
        f"Готово: сезонов — {summary['seasons']}, команд — {summary['teams']}, "
        f"игроков — {summary['players']}, матчей сыграно — {summary['matches']}."
    )
    print(f"Судья ref-ivanov, пароль (показывается один раз): {summary['referee_password']}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(1)
