"""Поправка статистики из архива старого сайта (ТЗ, раздел 7; задача 5.0).

Поправка — недостающая положительная разница `max(0, профиль − протоколы)` по шести
показателям (игры, голы, передачи, жёлтые, красные, пропущенные). Прибавляется только к
статистике **за всё время**: к итогу в профиле игрока (`total`) и к рейтингам без фильтров
по сезону и турниру. Разбивки по сезонам/турнирам, лидеры турнира, статистика команды в
турнире и автоматические награды считаются только по протоколам.
"""

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ArchivePlayerStat
from app.services.stats import PlayerStats

# Поля поправки (совпадают с колонками `player_stats_adjustment` и полями `PlayerStats`)
ADJUSTMENT_FIELDS = ("games", "goals", "assists", "yellow_cards", "red_cards", "conceded")


async def set_stats_adjustment(
    session: AsyncSession,
    player_id: int,
    *,
    games: int = 0,
    goals: int = 0,
    assists: int = 0,
    yellow_cards: int = 0,
    red_cards: int = 0,
    conceded: int = 0,
) -> ArchivePlayerStat:
    """Идемпотентная запись поправки игрока (повторный импорт обновляет, а не дублирует).

    Значения — недостающая положительная разница (все >= 0; проверяется CHECK в БД).
    """
    row = await session.get(ArchivePlayerStat, player_id)
    values = {
        "games": games,
        "goals": goals,
        "assists": assists,
        "yellow_cards": yellow_cards,
        "red_cards": red_cards,
        "conceded": conceded,
    }
    if row is None:
        row = ArchivePlayerStat(player_id=player_id, **values)
        session.add(row)
    else:
        for key, value in values.items():
            setattr(row, key, value)
    await session.flush()
    return row


async def get_stats_adjustments(
    session: AsyncSession, player_ids: Iterable[int] | None = None
) -> dict[int, ArchivePlayerStat]:
    """Поправки игроков (все или по списку `player_ids`): player_id → запись."""
    query = select(ArchivePlayerStat)
    if player_ids is not None:
        ids = list(player_ids)
        if not ids:
            return {}
        query = query.where(ArchivePlayerStat.player_id.in_(ids))
    rows = await session.scalars(query)
    return {row.player_id: row for row in rows}


def apply_adjustment(stats: PlayerStats, adjustment: ArchivePlayerStat) -> None:
    """Прибавить поправку к итоговой статистике игрока (за всё время).

    Поправка касается только шести полей; `mvp`, `clean_sheets` и `goalkeeper_games` не
    меняются (остаются из протоколов, ТЗ раздел 7).
    """
    for field in ADJUSTMENT_FIELDS:
        setattr(stats, field, getattr(stats, field) + getattr(adjustment, field))


def apply_adjustments(
    totals: dict[int, PlayerStats], adjustments: dict[int, ArchivePlayerStat]
) -> None:
    """Прибавить поправки ко всем итогам, для которых они есть (in place)."""
    for player_id, adjustment in adjustments.items():
        item = totals.get(player_id)
        if item is not None:
            apply_adjustment(item, adjustment)
