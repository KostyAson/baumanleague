"""Панель админа: турниры, участники, расписание, сетка и суперкубок (задача 4.7).

Доступ только для роли `admin`. CRUD турниров и участников, генерация расписания лиги, генерация
сетки кубка, определение участников суперкубка, завершение турнира и назначение победителя.
Матчи и протоколы — в `app/api/admin/matches.py`.
"""

from fastapi import APIRouter, Query, Response, status

from app.api.deps import AdminUser, PaginationDep, SessionDep
from app.core.errors import AppError
from app.models.enums import TournamentType
from app.schemas.common import ErrorResponse, Page
from app.schemas.match import MatchAdminOut, ScheduleGenerateRequest
from app.schemas.season import TeamRef
from app.schemas.tournament import (
    BracketMatchOut,
    BracketRoundOut,
    SupercupParticipantsUpdate,
    TournamentAdminDetail,
    TournamentAdminOut,
    TournamentBracket,
    TournamentCreate,
    TournamentTeamAdminOut,
    TournamentTeamCreate,
    TournamentTeamUpdate,
    TournamentUpdate,
    WinnerUpdate,
)
from app.services import bracket, queries, schedule, supercup, tournament_status, tournaments

router = APIRouter(prefix="/admin", tags=["admin: tournaments"])

_ERRORS = {
    400: {"model": ErrorResponse, "description": "Некорректные данные"},
    404: {"model": ErrorResponse, "description": "Турнир, команда или сезон не найдены"},
    409: {"model": ErrorResponse, "description": "Конфликт (уникальность, занятость, сетка)"},
    422: {"model": ErrorResponse, "description": "Ошибка валидации"},
}


async def _bracket_response(
    session: SessionDep, tournament_id: int
) -> TournamentBracket:
    """Сетка кубка по раундам и слотам (тот же формат, что в публичном API)."""
    matches = await queries.get_bracket_matches(session, tournament_id)
    rows = await queries.collect_match_rows(session, matches)
    rounds: dict[int, list[BracketMatchOut]] = {}
    for row in rows:
        match = row.match
        if match.bracket_slot is None:
            continue
        rounds.setdefault(match.round, []).append(
            BracketMatchOut(
                id=match.id,
                slot=match.bracket_slot,
                home_team=TeamRef.model_validate(row.home_team) if row.home_team else None,
                away_team=TeamRef.model_validate(row.away_team) if row.away_team else None,
                home_score=match.home_score,
                away_score=match.away_score,
                home_penalties=match.home_penalties,
                away_penalties=match.away_penalties,
                status=match.status,
            )
        )
    return TournamentBracket(
        rounds=[BracketRoundOut(round=number, matches=rounds[number]) for number in sorted(rounds)]
    )


@router.get("/tournaments", response_model=Page[TournamentAdminOut], summary="Список турниров")
async def list_tournaments(
    session: SessionDep,
    _: AdminUser,
    pagination: PaginationDep,
    season: int | None = Query(default=None, description="Сезон"),
    tournament_type: TournamentType | None = Query(
        default=None, alias="type", description="Тип турнира: league, cup или supercup"
    ),
    division: int | None = Query(default=None, description="Дивизион (для лиг)"),
) -> Page[TournamentAdminOut]:
    """Турниры с фильтрами по сезону, типу и дивизиону (ТЗ, 3.3–3.5)."""
    items, total = await tournaments.list_tournaments(
        session,
        season_id=season,
        tournament_type=tournament_type,
        division_id=division,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return Page[TournamentAdminOut](
        items=[TournamentAdminOut.model_validate(tournament) for tournament in items],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/tournaments/{tournament_id}",
    response_model=TournamentAdminDetail,
    responses=_ERRORS,
    summary="Турнир с участниками",
)
async def get_tournament(
    tournament_id: int, session: SessionDep, _: AdminUser
) -> TournamentAdminDetail:
    """Турнир и его участники с посевом и ручным тай-брейком (задача 4.7)."""
    tournament = await tournaments.get_tournament(session, tournament_id)
    participants = await queries.list_tournament_teams(session, tournament.id)
    return TournamentAdminDetail(
        **TournamentAdminOut.model_validate(tournament).model_dump(),
        teams=[
            TournamentTeamAdminOut.model_validate(entry.tournament_team)
            for entry in participants
        ],
    )


@router.post(
    "/tournaments",
    response_model=TournamentAdminOut,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Создать турнир",
)
async def create_tournament(
    payload: TournamentCreate, session: SessionDep, admin: AdminUser
) -> TournamentAdminOut:
    """Создание лиги, кубка или суперкубка (ТЗ, 3.3–3.5)."""
    tournament = await tournaments.create_tournament(
        session,
        payload.season_id,
        payload.type,
        division_id=payload.division_id,
        name=payload.name,
        rounds_count=payload.rounds_count,
        external_id=payload.external_id,
        actor_id=admin.id,
    )
    result = TournamentAdminOut.model_validate(tournament)
    await session.commit()
    return result


@router.patch(
    "/tournaments/{tournament_id}",
    response_model=TournamentAdminOut,
    responses=_ERRORS,
    summary="Правка турнира",
)
async def update_tournament(
    tournament_id: int, payload: TournamentUpdate, session: SessionDep, admin: AdminUser
) -> TournamentAdminOut:
    """Правка названия, числа кругов и статуса (ТЗ, 2.1)."""
    data = payload.model_dump(exclude_unset=True)
    tournament = await tournaments.update_tournament(
        session, tournament_id, actor_id=admin.id, **data
    )
    result = TournamentAdminOut.model_validate(tournament)
    await session.commit()
    return result


@router.delete(
    "/tournaments/{tournament_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
    summary="Удалить турнир",
)
async def delete_tournament(tournament_id: int, session: SessionDep, admin: AdminUser) -> Response:
    """Удаление пустого турнира (без матчей и личных наград)."""
    await tournaments.delete_tournament(session, tournament_id, actor_id=admin.id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/tournaments/{tournament_id}/teams",
    response_model=TournamentTeamAdminOut,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Добавить команду в турнир",
)
async def add_tournament_team(
    tournament_id: int, payload: TournamentTeamCreate, session: SessionDep, admin: AdminUser
) -> TournamentTeamAdminOut:
    """Добавление участника с посевом, проходом без игры и тай-брейком (ТЗ, 3.3, 3.4)."""
    row = await tournaments.add_tournament_team(
        session,
        tournament_id,
        payload.team_id,
        seed=payload.seed,
        has_bye=payload.has_bye,
        tiebreak_override=payload.tiebreak_override,
        actor_id=admin.id,
    )
    result = TournamentTeamAdminOut.model_validate(row)
    await session.commit()
    return result


@router.put(
    "/tournaments/{tournament_id}/teams/{team_id}",
    response_model=TournamentTeamAdminOut,
    responses=_ERRORS,
    summary="Правка участия команды в турнире",
)
async def update_tournament_team(
    tournament_id: int,
    team_id: int,
    payload: TournamentTeamUpdate,
    session: SessionDep,
    admin: AdminUser,
) -> TournamentTeamAdminOut:
    """Посев, проход без игры и ручной тай-брейк (`tiebreak_override`) (ТЗ, 3.3, 3.4)."""
    data = payload.model_dump(exclude_unset=True)
    row = await tournaments.update_tournament_team(
        session, tournament_id, team_id, actor_id=admin.id, **data
    )
    result = TournamentTeamAdminOut.model_validate(row)
    await session.commit()
    return result


@router.delete(
    "/tournaments/{tournament_id}/teams/{team_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
    summary="Удалить команду из турнира",
)
async def remove_tournament_team(
    tournament_id: int, team_id: int, session: SessionDep, admin: AdminUser
) -> Response:
    """Удаление участника турнира (ТЗ, 3.3, 3.4)."""
    await tournaments.remove_tournament_team(
        session, tournament_id, team_id, actor_id=admin.id
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/tournaments/{tournament_id}/teams/add-league-teams",
    response_model=list[TournamentTeamAdminOut],
    responses=_ERRORS,
    summary="Добавить в кубок все команды лиг сезона",
)
async def add_league_teams(
    tournament_id: int, session: SessionDep, admin: AdminUser
) -> list[TournamentTeamAdminOut]:
    """Все команды лиг сезона в кубок; уже добавленные пропускаются (ТЗ, 3.4)."""
    rows = await tournaments.add_all_league_teams_to_cup(
        session, tournament_id, actor_id=admin.id
    )
    result = [TournamentTeamAdminOut.model_validate(row) for row in rows]
    await session.commit()
    return result


@router.post(
    "/tournaments/{tournament_id}/schedule/generate",
    response_model=list[MatchAdminOut],
    responses=_ERRORS,
    summary="Сгенерировать расписание лиги",
)
async def generate_schedule(
    tournament_id: int,
    payload: ScheduleGenerateRequest,
    session: SessionDep,
    admin: AdminUser,
) -> list[MatchAdminOut]:
    """Круговое расписание лиги по методу кругов (ТЗ, 3.7)."""
    matches = await schedule.generate_league_schedule(
        session,
        tournament_id,
        start_at=payload.start_at,
        interval_days=payload.interval_days,
        replace=payload.replace,
        actor_id=admin.id,
    )
    result = [MatchAdminOut.model_validate(match) for match in matches]
    await session.commit()
    return result


@router.post(
    "/tournaments/{tournament_id}/bracket/generate",
    response_model=TournamentBracket,
    responses=_ERRORS,
    summary="Сгенерировать сетку кубка",
)
async def generate_bracket(
    tournament_id: int, session: SessionDep, admin: AdminUser
) -> TournamentBracket:
    """Формирование сетки кубка в БД: посев, проходы без игры и матчи (ТЗ, 3.4)."""
    await bracket.generate_bracket(session, tournament_id, actor_id=admin.id)
    result = await _bracket_response(session, tournament_id)
    await session.commit()
    return result


@router.post(
    "/seasons/{season_id}/supercup/determine",
    response_model=MatchAdminOut,
    responses=_ERRORS,
    summary="Определить участников суперкубка",
)
async def determine_supercup(
    season_id: int, session: SessionDep, admin: AdminUser
) -> MatchAdminOut:
    """Победитель Кубка и победитель Лиги инженеров; при совпадении — 2-е место лиги (ТЗ, 3.5)."""
    match = await supercup.determine_supercup_participants(
        session, season_id, actor_id=admin.id
    )
    result = MatchAdminOut.model_validate(match)
    await session.commit()
    return result


@router.put(
    "/tournaments/{tournament_id}/supercup-participants",
    response_model=MatchAdminOut,
    responses=_ERRORS,
    summary="Изменить участников суперкубка",
)
async def set_supercup_participants(
    tournament_id: int,
    payload: SupercupParticipantsUpdate,
    session: SessionDep,
    admin: AdminUser,
) -> MatchAdminOut:
    """Ручная правка участников суперкубка админом (ТЗ, 3.5)."""
    tournament = await tournaments.get_tournament(session, tournament_id)
    if tournament.type != TournamentType.SUPERCUP:
        raise AppError("NOT_A_SUPERCUP", "Участники задаются только у суперкубка")
    match = await supercup.set_supercup_participants(
        session,
        tournament.season_id,
        payload.home_team_id,
        payload.away_team_id,
        actor_id=admin.id,
    )
    result = MatchAdminOut.model_validate(match)
    await session.commit()
    return result


@router.post(
    "/tournaments/{tournament_id}/finish",
    response_model=TournamentAdminOut,
    responses=_ERRORS,
    summary="Завершить турнир",
)
async def finish_tournament(
    tournament_id: int, session: SessionDep, admin: AdminUser
) -> TournamentAdminOut:
    """Ручное завершение турнира с определением победителя (ТЗ, 2.11)."""
    tournament = await tournament_status.finish_tournament(
        session, tournament_id, actor_id=admin.id
    )
    result = TournamentAdminOut.model_validate(tournament)
    await session.commit()
    return result


@router.put(
    "/tournaments/{tournament_id}/winner",
    response_model=TournamentAdminOut,
    responses=_ERRORS,
    summary="Назначить победителя турнира",
)
async def set_winner(
    tournament_id: int, payload: WinnerUpdate, session: SessionDep, admin: AdminUser
) -> TournamentAdminOut:
    """Ручное назначение победителя; команда должна участвовать в турнире (ТЗ, 2.11)."""
    tournament = await tournament_status.set_winner(
        session, tournament_id, payload.team_id, actor_id=admin.id
    )
    result = TournamentAdminOut.model_validate(tournament)
    await session.commit()
    return result


