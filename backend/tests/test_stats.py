"""Статистика игроков (ТЗ, раздел 7). Ожидания посчитаны вручную."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import Match, MatchEvent, MatchLineup, Player, Season, Team, Tournament
from app.models.enums import EventType, MatchStatus, TechnicalResult
from app.services.stats import PlayerStats, compute_stats, fold, get_leaders, rank_players
from tests.factories import make_match, make_player, make_season, make_team, make_tournament


async def player_stats(
    session: AsyncSession, player_id: int, **filters
) -> tuple[PlayerStats, dict[int, PlayerStats]]:
    """Итог и разбивка по турнирам: `compute_stats` + `fold`.

    Раньше это делал сервисный хелпер `stats.get_player_stats`, удалённый как мёртвый код
    (задача 6.1). Теперь тесты собирают то же самое напрямую из публичных функций расчёта.
    """
    raw = await compute_stats(session, player_id=player_id, **filters)
    by_tournament = {tournament_id: item for (_, tournament_id), item in raw.items()}
    return fold(raw).get(player_id, PlayerStats(player_id)), by_tournament


async def player_total(session: AsyncSession, player_id: int, **filters) -> PlayerStats:
    """Итоговая статистика игрока за всё время (см. `player_stats`)."""
    total, _ = await player_stats(session, player_id, **filters)
    return total


class World:
    """Две команды в одной лиге: по вратарю и по два полевых игрока."""

    season: Season
    league: Tournament
    home: Team
    away: Team
    hgk: Player
    h1: Player
    h2: Player
    agk: Player
    a1: Player

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def build(self) -> "World":
        s = self.session
        self.season = await make_season(s)
        self.league = await make_tournament(s, self.season)
        self.home, self.away = await make_team(s), await make_team(s)
        self.hgk, self.h1, self.h2, self.agk, self.a1 = [await make_player(s) for _ in range(5)]
        return self

    async def play(
        self,
        score: tuple[int, int],
        events: list[tuple[EventType, Player, Player | None]] = (),
        *,
        home_lineup: tuple[Player, ...] | None = None,
        away_lineup: tuple[Player, ...] | None = None,
        mvp: Player | None = None,
        **extra,
    ) -> Match:
        match = await make_match(
            self.session, self.league, self.home, self.away,
            home_score=score[0], away_score=score[1], mvp_player_id=mvp.id if mvp else None,
            **extra,
        )  # fmt: skip
        home_lineup = home_lineup or (self.hgk, self.h1, self.h2)
        away_lineup = away_lineup or (self.agk, self.a1)
        for team, lineup, gk in ((self.home, home_lineup, self.hgk), (self.away, away_lineup, self.agk)):
            for player in lineup:
                self.session.add(
                    MatchLineup(
                        match_id=match.id, player_id=player.id, team_id=team.id,
                        is_goalkeeper=player is gk,
                    )
                )  # fmt: skip
        for kind, player, assist in events:
            team = self.home if player in (self.hgk, self.h1, self.h2) else self.away
            if kind == EventType.OWN_GOAL:
                pass  # автогол записывается на команду игрока, счёт уже задан в score
            self.session.add(
                MatchEvent(
                    match_id=match.id, team_id=team.id, type=kind, player_id=player.id,
                    assist_player_id=assist.id if assist else None,
                )
            )  # fmt: skip
        await self.session.flush()
        return match


@pytest.fixture
async def world(session: AsyncSession) -> World:
    return await World(session).build()


async def test_basic_counters(session: AsyncSession, world: World) -> None:
    w = world
    await w.play(
        (2, 0),
        [
            (EventType.GOAL, w.h1, w.h2),
            (EventType.PENALTY_GOAL, w.h1, None),
            (EventType.YELLOW, w.h2, None),
            (EventType.RED, w.a1, None),
        ],
        mvp=w.h1,
    )
    await w.play((1, 1), [(EventType.GOAL, w.h1, None), (EventType.GOAL, w.a1, None)])

    h1 = (await player_total(session, w.h1.id))
    assert (h1.games, h1.goals, h1.assists, h1.mvp) == (2, 3, 0, 1)
    assert h1.goals_per_game == 1.5
    assert h1.goal_contributions == 3
    h2 = (await player_total(session, w.h2.id))
    assert (h2.games, h2.goals, h2.assists, h2.yellow_cards, h2.red_cards) == (2, 0, 1, 1, 0)
    a1 = (await player_total(session, w.a1.id))
    assert (a1.goals, a1.red_cards, a1.yellow_cards) == (1, 1, 0)


async def test_goals_per_game_rounds_to_two_places(session: AsyncSession, world: World) -> None:
    w = world
    for goals in (1, 0, 0):
        events = [(EventType.GOAL, w.h1, None)] * goals
        await w.play((goals, 0), events)
    assert (await player_total(session, w.h1.id)).goals_per_game == 0.33


async def test_second_yellow_counts_as_red_not_yellow(session: AsyncSession, world: World) -> None:
    w = world
    await w.play(
        (0, 0),
        [(EventType.YELLOW, w.h1, None), (EventType.SECOND_YELLOW, w.h1, None), (EventType.RED, w.h2, None)],
    )
    h1 = (await player_total(session, w.h1.id))
    assert (h1.yellow_cards, h1.red_cards) == (1, 1)
    assert (await player_total(session, w.h2.id)).red_cards == 1


async def test_own_goals_do_not_count_for_scorer(session: AsyncSession, world: World) -> None:
    w = world
    # автогол h1: соперник получает очко в счёт
    await w.play((0, 1), [(EventType.OWN_GOAL, w.h1, None)])
    assert (await player_total(session, w.h1.id)).goals == 0
    # вратарь пропустил мяч, который забил свой: это входит в пропущенные
    gk = (await player_total(session, w.hgk.id))
    assert (gk.conceded, gk.clean_sheets) == (1, 0)


async def test_assists_only_from_goals(session: AsyncSession, world: World) -> None:
    w = world
    await w.play(
        (2, 0),
        [(EventType.GOAL, w.h1, w.h2), (EventType.PENALTY_GOAL, w.h1, w.hgk)],
    )
    assert (await player_total(session, w.h2.id)).assists == 1
    assert (await player_total(session, w.hgk.id)).assists == 1


async def test_goalkeeper_conceded_and_clean_sheets(session: AsyncSession, world: World) -> None:
    w = world
    await w.play((3, 0))  # сухой у вратаря гостей, пропущено 3 у хозяев
    await w.play((1, 2))
    await w.play((0, 0))
    hgk = (await player_total(session, w.hgk.id))
    agk = (await player_total(session, w.agk.id))
    assert (hgk.conceded, hgk.clean_sheets, hgk.goalkeeper_games) == (2, 2, 3)
    assert (agk.conceded, agk.clean_sheets) == (4, 1)
    # полевые игроки вратарской статистики не имеют
    h1 = (await player_total(session, w.h1.id))
    assert (h1.conceded, h1.clean_sheets, h1.goalkeeper_games) == (0, 0, 0)


async def test_penalty_shootout_not_counted(session: AsyncSession, world: World) -> None:
    w = world
    await w.play((1, 1), [(EventType.GOAL, w.h1, None)], home_penalties=5, away_penalties=4)
    assert (await player_total(session, w.h1.id)).goals == 1
    # вратарь хозяев пропустил 1 (не с учётом пенальти)
    assert (await player_total(session, w.hgk.id)).conceded == 1
