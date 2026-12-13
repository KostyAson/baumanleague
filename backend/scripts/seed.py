"""Тестовые данные для сайта: `python -m scripts.seed [--reset] [--yes]`.

Наполняет БД правдоподобным набором: 3 дивизиона, 30 команд с аккаунтами, составы по 12–15
игроков, площадки, судья; прошлый сезон (полностью сыгран: лиги, кубок и суперкубок) и текущий
сезон (идёт: расписание, часть сыгранных матчей, сетка кубка).

Данные создаются через сервисы (`app/services/`), прямых вставок в таблицы нет. Единственное
исключение — аккаунт судьи: сервиса создания пользователей пока нет (появится в задаче 4.2),
поэтому он создаётся напрямую, как в `scripts/create_admin.py`. Логины и пароли команд пишутся
в `seed_credentials.csv` (файл добавлен в `.gitignore`).
"""

import argparse
import asyncio
import csv
import random
import sys
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text

from app.core.config import BACKEND_DIR, settings
from app.core.db import SessionLocal, engine
from app.core.security import generate_password, hash_password
from app.models import Base, Match, Tournament, User
from app.models.enums import (
    EventType,
    JoinedVia,
    MatchStatus,
    ProtocolStatus,
    SeasonHalf,
    UserRole,
)
from app.services import (
    bracket,
    catalog,
    players,
    protocol,
    schedule,
    seasons,
    squads,
    supercup,
    teams,
    tournaments,
)
from app.services.audit import log_action

# Структура данных
DIVISIONS = (("Лига инженеров", 1), ("Лига магистров", 2), ("Лига бакалавров", 3))
TEAMS_PER_DIVISION = 10
PLAYERS_MIN, PLAYERS_MAX = 12, 15
LINEUP_SIZE = 8  # формат 8×8 (ТЗ, 3.2)
GOALS_MAX = 5
CREDENTIALS_FILE = "seed_credentials.csv"

# Сезоны: прошлый полностью сыгран, текущий идёт (включает дату запуска скрипта)
PREVIOUS_SEASON = dict(year=2026, half=SeasonHalf.SPRING,
                       start_date=date(2026, 2, 1), end_date=date(2026, 6, 15))
CURRENT_SEASON = dict(year=2026, half=SeasonHalf.AUTUMN,
                      start_date=date(2026, 9, 1), end_date=date(2026, 12, 20))
# Сколько туров лиг и матчей кубка играется в текущем сезоне (он должен остаться «идущим»)
CURRENT_LEAGUE_ROUNDS = 3
CURRENT_CUP_MATCHES = 2

TEAM_NAMES = (
    "Бауманские львы", "Заря", "Спутник", "Комета", "Фортуна", "Метеор", "Атлант", "Гранит",
    "Кобальт", "Эверест", "Гелиос", "Пантера", "Титан", "Арсенал-М", "Витязь", "Динамо-Б",
    "Легион", "Смена", "Орбита", "Пегас", "Ретро", "Сатурн", "Тандем", "Урожай", "Факел",
    "Циклон", "Штурм", "Электрон", "Юпитер", "Ястреб",
)
VENUES = (
    ("Стадион «Наука»", "ул. Бауманская, 1"),
    ("Площадка «Металлург»", "Рубцовская наб., 5"),
    ("Поле «Технопарк»", "2-я Бауманская, 12"),
)
FIRST_NAMES = (
    "Александр", "Артём", "Дмитрий", "Егор", "Иван", "Илья", "Кирилл", "Максим", "Мария",
    "Никита", "Павел", "Роман", "Сергей", "Тимофей", "Фёдор", "Юрий", "Андрей", "Борис",
)
LAST_NAMES = (
    "Иванов", "Петров", "Сидоров", "Кузнецов", "Смирнов", "Волков", "Морозов", "Новиков",
    "Фёдоров", "Егоров", "Павлов", "Козлов", "Степанов", "Николаев", "Орлов", "Андреев",
    "Макаров", "Никитин", "Захаров", "Зайцев", "Соловьёв", "Борисов", "Яковлев", "Григорьев",
    "Романов", "Воробьёв", "Сергеев", "Фролов", "Александров", "Дмитриев", "Королёв", "Гусев",
)


def _tz() -> ZoneInfo:
    return ZoneInfo(settings.timezone)


def _round_start(season, round_index: int) -> datetime:
    """Дата и время тура (раунда) внутри сезона: 7 дней между турами."""
    day = season.start_date + timedelta(days=6 + (round_index - 1) * 7)
    return datetime.combine(day, time(12, 0), tzinfo=_tz())


def _birth_date(rng: random.Random) -> date:
    return date(rng.randint(1999, 2007), rng.randint(1, 12), rng.randint(1, 28))


# --- Наполнение составов ----------------------------------------------------------------------


async def add_roster(session, team, rng: random.Random, joined_on: date) -> list:
    """Создаёт 12–15 игроков и зачисляет их в команду выбранного сезона."""
    roster = []
    for _ in range(rng.randint(PLAYERS_MIN, PLAYERS_MAX)):
        created = await players.create_player(
            session,
            last_name=rng.choice(LAST_NAMES),
            first_name=rng.choice(FIRST_NAMES),
            birth_date=_birth_date(rng),
            actor_id=None,
        )
        await squads.add_player_to_team(
            session,
            created.player.id,
            team.id,
            actor_id=None,
            joined_via=JoinedVia.INITIAL,
            today=joined_on,
        )
        roster.append(created.player)
    await teams.set_captain(session, team.id, roster[0].id, actor_id=None)
    return roster


# --- Проведение матчей ------------------------------------------------------------------------


def _choose_lineup(rng: random.Random, roster: list) -> tuple[list, list]:
    """Возвращает состав из 8 игроков `(player_id, номер, вратарь)` и самих игроков."""
    size = min(LINEUP_SIZE, len(roster))
    chosen = rng.sample(roster, size)
    lineup = [(player.id, number + 1, number == 0) for number, player in enumerate(chosen)]
    return lineup, chosen


def _build_events(rng: random.Random, home: list, home_score: int, away: list, away_score: int) -> list:
    """События матча: голы с ассистентами и минутами плюс иногда карточки."""
    events = []
    for chosen, goals in ((home, home_score), (away, away_score)):
        field = chosen[1:] or chosen  # поле без вратаря
        for _ in range(goals):
            scorer = rng.choice(field)
            assist = None
            if len(field) > 1 and rng.random() < 0.4:
                assist = rng.choice([p for p in field if p.id != scorer.id])
            events.append(
                protocol.EventInput(
                    EventType.GOAL, scorer.id, assist.id if assist else None, rng.randint(1, 60)
                )
            )
    for chosen in (home, away):
        if rng.random() < 0.6:
            carded = rng.choice(chosen)
            events.append(protocol.EventInput(EventType.YELLOW, carded.id, None, rng.randint(1, 60)))
    return events


async def play_match(session, match: Match, rosters: dict, rng: random.Random, *, has_penalties: bool) -> None:
    """Заполняет протокол матча и закрывает его: состав, события, счёт, MVP."""
    home_lineup, home_chosen = _choose_lineup(rng, rosters[match.home_team_id])
    away_lineup, away_chosen = _choose_lineup(rng, rosters[match.away_team_id])
    await protocol.set_lineup(session, match.id, match.home_team_id, home_lineup, actor_id=None)
    await protocol.set_lineup(session, match.id, match.away_team_id, away_lineup, actor_id=None)

    home_score, away_score = rng.randint(0, GOALS_MAX), rng.randint(0, GOALS_MAX)
    await protocol.set_events(
        session, match.id, _build_events(rng, home_chosen, home_score, away_chosen, away_score),
        actor_id=None,
    )
    home_penalties = away_penalties = None
    if has_penalties and home_score == away_score:
        home_penalties, away_penalties = rng.choice(
            ((4, 3), (5, 4), (6, 5), (3, 4), (4, 5), (5, 6))
        )
    mvp = rng.choice(home_chosen + away_chosen)
    await protocol.set_result(
        session,
        match.id,
        home_score=home_score,
        away_score=away_score,
        home_penalties=home_penalties,
        away_penalties=away_penalties,
        mvp_player_id=mvp.id,
        actor_id=None,
    )
    await protocol.close_protocol(session, match.id, actor_id=None)


async def ensure_date(session, match: Match, season, round_index: int) -> None:
    """Кубковые матчи создаются без даты: задаём её, чтобы игроки были в команде на дату матча."""
    if match.scheduled_at is not None:
        return
    await schedule.update_match(
        session, match.id, scheduled_at=_round_start(season, round_index), actor_id=None
    )


async def play_matches(session, matches: list, rosters: dict, rng: random.Random, *, has_penalties: bool) -> int:
    """Играет список матчей лиги или суперкубка (даты у них уже заданы)."""
    played = 0
    for match in matches:
        if match.home_team_id is None or match.away_team_id is None:
            continue
        await play_match(session, match, rosters, rng, has_penalties=has_penalties)
        played += 1
    return played


async def play_cup(session, cup: Tournament, rosters: dict, rng: random.Random, *, season, limit: int | None = None) -> int:
    """Играет раунды кубка по порядку, пока хватает команд. `limit` — сколько матчей максимум."""
    max_round = await session.scalar(
        select(func.max(Match.round)).where(Match.tournament_id == cup.id)
    )
    played = 0
    for round_index in range(1, (max_round or 0) + 1):
        matches = list(
            await session.scalars(
                select(Match)
                .where(
                    Match.tournament_id == cup.id,
                    Match.round == round_index,
                    Match.status == MatchStatus.SCHEDULED,
                    Match.protocol_status == ProtocolStatus.OPEN,
                )
                .order_by(Match.bracket_slot, Match.id)
            )
        )
        for match in matches:
            if match.home_team_id is None or match.away_team_id is None:
                continue
            if limit is not None and played >= limit:
                return played
            await ensure_date(session, match, season, round_index)
            await play_match(session, match, rosters, rng, has_penalties=True)
            played += 1
    return played


# --- Наполнение БД ----------------------------------------------------------------------------


async def seed(rng: random.Random) -> dict:
    """Создаёт тестовые данные через сервисы. Возвращает сводку по количеству записей."""
    async with SessionLocal() as session:
        divisions = {}
        for name, level in DIVISIONS:
            divisions[level] = await catalog.create_division(session, name=name, level=level)
        for name, address in VENUES:
            await catalog.create_venue(session, name=name, address=address, actor_id=None)

        # Команды: по 10 на дивизион, у каждой автоматически создаётся аккаунт (ТЗ, 4.1)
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

        # Прошлый сезон делаем текущим, чтобы составы зачислялись в него (ТЗ, 6.7)
        previous = await seasons.create_season(session, **PREVIOUS_SEASON, actor_id=None)
        await seasons.open_season(session, previous.id, actor_id=None)
        await seasons.create_transfer_window(
            session,
            previous.id,
            starts_on=PREVIOUS_SEASON["start_date"],
            ends_on=PREVIOUS_SEASON["start_date"] + timedelta(days=45),
            actor_id=None,
        )

        rosters: dict[int, list] = {}
        for team_id in team_levels:
            rosters[team_id] = await add_roster(
                session,
                await teams.get_team(session, team_id),
                rng,
                joined_on=PREVIOUS_SEASON["start_date"],
            )

        # Турниры прошлого сезона: три лиги и кубок всех команд
        previous_leagues = []
        for _, level in DIVISIONS:
            league = await tournaments.create_league(
                session, previous.id, division_id=divisions[level].id, actor_id=None
            )
            for team_id, team_level in team_levels.items():
                if team_level == level:
                    await tournaments.add_tournament_team(session, league.id, team_id, actor_id=None)
            await schedule.generate_league_schedule(
                session, league.id, start_at=_round_start(previous, 1), actor_id=None
            )
            previous_leagues.append(league)
        cup = await tournaments.create_cup(session, previous.id, actor_id=None)
        await tournaments.add_all_league_teams_to_cup(session, cup.id, actor_id=None)
        await bracket.generate_bracket(session, cup.id, actor_id=None)

        # Прошлый сезон доигрывается полностью: лиги, кубок и суперкубок (ТЗ, 3.4, 3.5)
        for league in previous_leagues:
            matches = list(
                await session.scalars(
                    select(Match)
                    .where(Match.tournament_id == league.id)
                    .order_by(Match.round, Match.id)
                )
            )
            await play_matches(session, matches, rosters, rng, has_penalties=False)
        await play_cup(session, cup, rosters, rng, season=previous)
        supercup_match = await supercup.determine_supercup_participants(
            session, previous.id, actor_id=None
        )
        await ensure_date(session, supercup_match, previous, 1)
        await play_matches(session, [supercup_match], rosters, rng, has_penalties=True)

        # Текущий сезон открывается и переносит составы прошлого (ТЗ, 6.7)
        current = await seasons.create_season(session, **CURRENT_SEASON, actor_id=None)
        _, carried = await seasons.open_season(session, current.id, actor_id=None)
        await seasons.create_transfer_window(
            session,
            current.id,
            starts_on=CURRENT_SEASON["start_date"],
            ends_on=CURRENT_SEASON["start_date"] + timedelta(days=45),
            actor_id=None,
        )

        current_leagues = []
        for _, level in DIVISIONS:
            league = await tournaments.create_league(
                session, current.id, division_id=divisions[level].id, actor_id=None
            )
            for team_id, team_level in team_levels.items():
                if team_level == level:
                    await tournaments.add_tournament_team(session, league.id, team_id, actor_id=None)
            await schedule.generate_league_schedule(
                session, league.id, start_at=_round_start(current, 1), actor_id=None
            )
            current_leagues.append(league)
        current_cup = await tournaments.create_cup(session, current.id, actor_id=None)
        await tournaments.add_all_league_teams_to_cup(session, current_cup.id, actor_id=None)
        await bracket.generate_bracket(session, current_cup.id, actor_id=None)

        # Текущий сезон сыгран частично: несколько туров лиг и пара матчей кубка
        for league in current_leagues:
            matches = list(
                await session.scalars(
                    select(Match)
                    .where(Match.tournament_id == league.id, Match.round <= CURRENT_LEAGUE_ROUNDS)
                    .order_by(Match.round, Match.id)
                )
            )
            await play_matches(session, matches, rosters, rng, has_penalties=False)
        await play_cup(session, current_cup, rosters, rng, season=current, limit=CURRENT_CUP_MATCHES)

        # Судья (сервиса создания пользователей пока нет) и назначение на несколько матчей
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
            session, None, "user.create", "user", referee.id,
            {"login": referee.login, "role": "referee"},
        )
        upcoming = list(
            await session.scalars(
                select(Match)
                .join(Tournament, Tournament.id == Match.tournament_id)
                .where(
                    Tournament.season_id == current.id,
                    Match.status == MatchStatus.SCHEDULED,
                    Match.home_team_id.is_not(None),
                    Match.away_team_id.is_not(None),
                )
                .order_by(Match.scheduled_at, Match.id)
                .limit(5)
            )
        )
        for match in upcoming:
            await protocol.assign_referee(session, match.id, referee.id, actor_id=None)

        await session.commit()
        _write_credentials(credentials)

        return {
            "teams": len(team_levels),
            "players": sum(len(roster) for roster in rosters.values()),
            "carried_over": carried,
            "referee_password": referee_password,
            "referee_matches": len(upcoming),
        }


def _write_credentials(credentials: list[tuple[str, str, str]]) -> None:
    path = BACKEND_DIR / CREDENTIALS_FILE
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["team", "login", "password"])
        writer.writerows(credentials)


async def reset_database() -> None:
    """Очищает все таблицы (кроме `alembic_version`), сохраняя схему и расширение btree_gist."""
    async with engine.begin() as conn:
        tables = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


def _confirm() -> bool:
    answer = input("Это удалит все данные в БД. Продолжить? [y/N]: ").strip().lower()
    return answer in ("y", "yes", "да", "д")


async def main() -> None:
    parser = argparse.ArgumentParser(description="Наполнить БД тестовыми данными")
    parser.add_argument("--reset", action="store_true", help="очистить БД перед заполнением")
    parser.add_argument(
        "--yes", action="store_true", help="не спрашивать подтверждение при --reset"
    )
    args = parser.parse_args()

    if args.reset:
        if not args.yes and not _confirm():
            print("Отменено.")
            return
        await reset_database()
        print("БД очищена.")

    try:
        summary = await seed(random.Random(20260101))
    finally:
        await engine.dispose()

    print(
        f"Готово: команд — {summary['teams']}, игроков — {summary['players']}, "
        f"перенесено в текущий сезон — {summary['carried_over']}, "
        f"назначено судье матчей — {summary['referee_matches']}."
    )
    print(f"Логины и пароли команд: {BACKEND_DIR / CREDENTIALS_FILE}")
    print(f"Судья ref-ivanov, пароль (показывается один раз): {summary['referee_password']}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(1)
