"""Публичные эндпоинты статистики (ТЗ, раздел 7, раздел 10).

Рейтинг игроков по показателю с фильтрами по сезону и турниру: место, игрок, команда, значение и
число игр. Только чтение, без авторизации.
"""

from fastapi import APIRouter, Query

from app.api.deps import PaginationDep, SessionDep
from app.schemas.season import PlayerRef, TeamRef
from app.schemas.tournament import LeaderEntry
from app.services import queries
from app.services.stats import METRICS

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("/leaders", response_model=list[LeaderEntry], summary="Рейтинг игроков")
async def get_stats_leaders(
    session: SessionDep,
    pagination: PaginationDep,
    metric: str = Query(description=f"Показатель: {', '.join(METRICS)}"),
    season: int | None = Query(default=None, description="Сезон"),
    tournament: int | None = Query(default=None, description="Турнир"),
) -> list[LeaderEntry]:
    """Рейтинг игроков по показателю (ТЗ, раздел 7) с фильтрами по сезону и турниру.

    Равные значения делят место, нулевые показатели в рейтинг не попадают. Неизвестный показатель —
    400 `UNKNOWN_METRIC`.
    """
    leaders = await queries.get_stats_leaders(
        session,
        metric,
        season_id=season,
        tournament_id=tournament,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return [
        LeaderEntry(
            place=line.place,
            player=PlayerRef.model_validate(line.player),
            team=TeamRef.model_validate(line.team) if line.team else None,
            value=line.value,
            games=line.games,
        )
        for line in leaders
    ]
