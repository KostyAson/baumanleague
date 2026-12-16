"""Публичные эндпоинты игроков (ТЗ, раздел 5, п. 8, раздел 10).

Список игроков с поиском и фильтром «свободный агент», профиль игрока (текущая команда или
свободный агент, капитанство, титулы, личные награды), статистика игрока (за всё время, по
сезонам и по турнирам), последние матчи и история перемещений. Только чтение, без авторизации.
"""

from fastapi import APIRouter, Query

from app.api.deps import PaginationDep, SessionDep
from app.api.public.matches import to_match_item
from app.schemas.common import ErrorResponse, Page
from app.schemas.match import MatchListItem
from app.schemas.player import (
    HistoryEventOut,
    PlayerDetail,
    PlayerListItem,
    PlayerSeasonStatsOut,
    PlayerStatsOut,
    PlayerStatsReport,
    PlayerTournamentStatsOut,
)
from app.schemas.season import PlayerRef, SeasonAward, SeasonListItem, TeamRef, TournamentRef
from app.schemas.team import TrophyOut
from app.services import history, queries
from app.services.players import get_player
from app.services.stats import PlayerStats

router = APIRouter(prefix="/players", tags=["players"])

_PLAYER_NOT_FOUND = {404: {"model": ErrorResponse, "description": "Игрок не найден"}}


def _trophy_out(trophy: history.Trophy) -> TrophyOut:
    return TrophyOut(
        tournament_id=trophy.tournament_id,
        name=trophy.name,
        type=trophy.type,
        season_id=trophy.season_id,
        season_name=trophy.season_name,
        place=trophy.place,
    )


def _award_out(item: queries.SeasonAward) -> SeasonAward:
    return SeasonAward(
        source=item.source,
        player=PlayerRef.model_validate(item.player),
        team=TeamRef.model_validate(item.team) if item.team else None,
        tournament=TournamentRef.model_validate(item.tournament) if item.tournament else None,
        category=item.category,
        value=item.value,
        games=item.games,
        award_type=item.award_type,
    )


def _stats_out(stats: PlayerStats) -> PlayerStatsOut:
    return PlayerStatsOut(
        games=stats.games,
        goals=stats.goals,
        assists=stats.assists,
        goal_contributions=stats.goal_contributions,
        goals_per_game=stats.goals_per_game,
        yellow_cards=stats.yellow_cards,
        red_cards=stats.red_cards,
        mvp=stats.mvp,
        conceded=stats.conceded,
        clean_sheets=stats.clean_sheets,
    )


@router.get("", response_model=Page[PlayerListItem], summary="Список игроков")
async def list_players(
    session: SessionDep,
    pagination: PaginationDep,
    search: str | None = Query(default=None, description="Поиск по ФИО"),
    free_agent: bool = Query(default=False, description="Только свободные агенты"),
) -> Page[PlayerListItem]:
    """Игроки с поиском по ФИО и пагинацией (ТЗ, 5 п. 8); `free_agent=true` — только свободные агенты."""
    players, total = await queries.list_players(
        session,
        search=search,
        free_agent=free_agent,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return Page[PlayerListItem](
        items=[PlayerListItem.model_validate(player) for player in players],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get("/{player_id}", response_model=PlayerDetail, responses=_PLAYER_NOT_FOUND)
async def get_player_detail(player_id: int, session: SessionDep) -> PlayerDetail:
    """Профиль игрока (ТЗ, 5 п. 8): команда или свободный агент, признак «легионер», капитанство,
    титулы, награды."""
    player = await get_player(session, player_id)
    team = await queries.get_player_current_team(session, player.id)
    captain_of = await queries.get_player_captain_of(session, player.id)
    titles = await history.get_player_titles(session, player.id)
    awards = await queries.get_player_awards_overview(session, player.id)
    return PlayerDetail(
        id=player.id,
        last_name=player.last_name,
        first_name=player.first_name,
        middle_name=player.middle_name,
        photo_url=player.photo_url,
        birth_date=player.birth_date,
        is_legionnaire=player.is_legionnaire,
        team=TeamRef.model_validate(team) if team else None,
        captain_of=TeamRef.model_validate(captain_of) if captain_of else None,
        titles=[_trophy_out(trophy) for trophy in titles],
        awards=[_award_out(item) for item in awards],
    )


@router.get("/{player_id}/stats", response_model=PlayerStatsReport, responses=_PLAYER_NOT_FOUND)
async def get_player_stats(player_id: int, session: SessionDep) -> PlayerStatsReport:
    """Статистика игрока (ТЗ, 5 п. 8, 7): за всё время, по сезонам и по турнирам."""
    await get_player(session, player_id)
    report = await queries.get_player_stats_report(session, player_id)
    return PlayerStatsReport(
        total=_stats_out(report.total),
        by_season=[
            PlayerSeasonStatsOut(
                season=SeasonListItem.model_validate(item.season), stats=_stats_out(item.stats)
            )
            for item in report.seasons
        ],
        by_tournament=[
            PlayerTournamentStatsOut(
                tournament=TournamentRef.model_validate(item.tournament),
                stats=_stats_out(item.stats),
            )
            for item in report.tournaments
        ],
    )


@router.get("/{player_id}/matches", response_model=Page[MatchListItem], responses=_PLAYER_NOT_FOUND)
async def get_player_matches(
    player_id: int,
    session: SessionDep,
    limit: int = Query(default=10, ge=1, le=100, description="Размер страницы (1..100)"),
    offset: int = Query(default=0, ge=0, description="Смещение от начала списка"),
) -> Page[MatchListItem]:
    """Последние сыгранные матчи игрока (ТЗ, 5 п. 8, 7): по 10 по умолчанию, с пагинацией."""
    await get_player(session, player_id)
    items, total = await queries.list_player_matches(
        session, player_id, limit=limit, offset=offset
    )
    rows = await queries.collect_match_rows(session, items)
    return Page[MatchListItem](
        items=[to_match_item(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{player_id}/history", response_model=list[HistoryEventOut], responses=_PLAYER_NOT_FOUND
)
async def get_player_history(player_id: int, session: SessionDep) -> list[HistoryEventOut]:
    """История перемещений игрока (ТЗ, 5 п. 8, 6.6). Текст формирует фронтенд."""
    await get_player(session, player_id)
    events = await history.get_player_history(session, player_id)
    return [
        HistoryEventOut(
            date=event.date,
            type=event.type,
            from_team=TeamRef.model_validate(event.from_team) if event.from_team else None,
            to_team=TeamRef.model_validate(event.to_team) if event.to_team else None,
        )
        for event in events
    ]

