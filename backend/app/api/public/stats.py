"""Публичные эндпоинты статистики (ТЗ, раздел 7, раздел 10).

Рейтинг игроков по показателю с фильтрами по сезону и турниру: место, игрок, команда, значение и
число игр. Список отдаётся форматом `Page` (задача 4.3): `total` — число игроков с ненулевым
показателем. Только чтение, без авторизации.
"""

from fastapi import APIRouter, Query

from app.api.deps import PaginationDep, SessionDep
from app.schemas.common import Page
from app.schemas.season import PlayerRef, TeamRef
from app.schemas.tournament import LeaderEntry
from app.services import queries
from app.services.stats import METRICS

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("/leaders", response_model=Page[LeaderEntry], summary="Рейтинг игроков")
async def get_stats_leaders(
    session: SessionDep,
    pagination: PaginationDep,
    metric: str = Query(description=f"Показатель: {', '.join(METRICS)}"),
    season: int | None = Query(default=None, description="Сезон"),
    tournament: int | None = Query(default=None, description="Турнир"),
) -> Page[LeaderEntry]:
    """Рейтинг игроков по показателю (ТЗ, раздел 7) с фильтрами по сезону и турниру.

    Равные значения делят место, нулевые показатели в рейтинг не попадают, `total` — число
    игроков с ненулевым показателем (задача 4.3). Неизвестный показатель — 400 `UNKNOWN_METRIC`.
    """
    leaders, total = await queries.get_stats_leaders(
        session,
        metric,
        season_id=season,
        tournament_id=tournament,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return Page[LeaderEntry](
        items=[
            LeaderEntry(
                place=line.place,
                player=PlayerRef.model_validate(line.player),
                team=TeamRef.model_validate(line.team) if line.team else None,
                value=line.value,
                games=line.games,
            )
            for line in leaders
        ],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )
