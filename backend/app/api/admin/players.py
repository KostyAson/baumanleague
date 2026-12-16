"""Панель админа: игроки (ТЗ, разделы 4.3, 6.2, 6.8, 6.10, 10; задача 4.5).

Доступ только для роли `admin`. Создание игрока без заявки (с поиском дублей), правка ФИО и
даты рождения, признак «легионер» и фото. Каждое изменение пишется в аудит.

Список игроков с признаком «легионер» и текущей командой, карточка игрока и удаление игрока
без истории (`GET /admin/players`, `GET /admin/players/{id}`, `DELETE /admin/players/{id}`) —
задачи 3.2, 3.7 плана исправлений.
"""

from fastapi import APIRouter, File, Query, Response, UploadFile, status
from sqlalchemy import select

from app.api.deps import AdminUser, PaginationDep, SessionDep
from app.models import Season
from app.schemas.common import ErrorResponse, MediaFileOut, Page
from app.schemas.player import (
    CreatedPlayerOut,
    LegionnaireUpdate,
    PlayerAdminDetail,
    PlayerAdminListItem,
    PlayerAdminMembership,
    PlayerAdminOut,
    PlayerCreate,
    PlayerUpdate,
)
from app.schemas.season import SeasonListItem, TeamRef
from app.services import files, legionnaires, players, queries
from app.services.players import get_player

router = APIRouter(prefix="/admin/players", tags=["admin: players"])

_ERRORS = {
    400: {"model": ErrorResponse, "description": "Некорректные данные"},
    404: {"model": ErrorResponse, "description": "Игрок не найден"},
    409: {"model": ErrorResponse, "description": "Конфликт (лимит легионеров, ссылки)"},
    422: {"model": ErrorResponse, "description": "Ошибка валидации или файла"},
}


@router.get("", response_model=Page[PlayerAdminListItem], summary="Список игроков")
async def list_players(
    session: SessionDep,
    _: AdminUser,
    pagination: PaginationDep,
    search: str | None = Query(default=None, description="Поиск по ФИО"),
    team: int | None = Query(default=None, description="Игроки команды (активное членство)"),
    free_agent: bool = Query(default=False, description="Только свободные агенты"),
    legionnaire: bool | None = Query(
        default=None, description="Только легионеры (true) или не легионеры (false)"
    ),
) -> Page[PlayerAdminListItem]:
    """Игроки с поиском, фильтрами по команде, свободным агентам и легионерам (задача 3.2).

    В строке списка — признак «легионер» и текущая команда.
    """
    rows, total = await queries.list_admin_players(
        session,
        search=search,
        team_id=team,
        free_agent=free_agent,
        legionnaire=legionnaire,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return Page[PlayerAdminListItem](
        items=[
            PlayerAdminListItem(
                **PlayerAdminOut.model_validate(row.player).model_dump(),
                team=TeamRef.model_validate(row.team) if row.team else None,
            )
            for row in rows
        ],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/{player_id}",
    response_model=PlayerAdminDetail,
    responses=_ERRORS,
    summary="Карточка игрока: команда, история членств, капитанство",
)
async def get_player_detail(
    player_id: int, session: SessionDep, _: AdminUser
) -> PlayerAdminDetail:
    """Игрок, текущая команда, история членств и капитанство (задача 3.2)."""
    player = await get_player(session, player_id)
    team = await queries.get_player_current_team(session, player.id)
    captain_of = await queries.get_player_captain_of(session, player.id)
    memberships = await queries.get_player_memberships_admin(session, player.id)
    team_ids = {membership.team_id for membership in memberships}
    season_ids = {membership.season_id for membership in memberships}
    teams = await queries.load_teams(session, team_ids)
    seasons = {
        season.id: season
        for season in await session.scalars(
            select(Season).where(Season.id.in_(season_ids))
        )
    } if season_ids else {}
    return PlayerAdminDetail(
        **PlayerAdminOut.model_validate(player).model_dump(),
        team=TeamRef.model_validate(team) if team else None,
        captain_of=TeamRef.model_validate(captain_of) if captain_of else None,
        memberships=[
            PlayerAdminMembership(
                membership_id=membership.id,
                team=TeamRef.model_validate(teams[membership.team_id]),
                season=SeasonListItem.model_validate(seasons[membership.season_id]),
                joined_on=membership.joined_on,
                left_on=membership.left_on,
                joined_via=membership.joined_via,
                left_via=membership.left_via,
                shirt_number=membership.shirt_number,
            )
            for membership in memberships
        ],
    )


@router.post(
    "",
    response_model=CreatedPlayerOut,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Создать игрока (возвращает возможные дубли)",
)
async def create_player(
    payload: PlayerCreate, session: SessionDep, admin: AdminUser
) -> CreatedPlayerOut:
    """Создание игрока админом без заявки (ТЗ, 6.2). Дубли не блокируют создание."""
    created = await players.create_player(
        session,
        last_name=payload.last_name,
        first_name=payload.first_name,
        middle_name=payload.middle_name,
        birth_date=payload.birth_date,
        photo_url=payload.photo_url,
        is_legionnaire=payload.is_legionnaire,
        external_id=payload.external_id,
        actor_id=admin.id,
    )
    result = CreatedPlayerOut(
        player=PlayerAdminOut.model_validate(created.player),
        duplicates=[PlayerAdminOut.model_validate(player) for player in created.duplicates],
    )
    await session.commit()
    return result


@router.patch(
    "/{player_id}",
    response_model=PlayerAdminOut,
    responses=_ERRORS,
    summary="Правка ФИО и даты рождения игрока",
)
async def update_player(
    player_id: int, payload: PlayerUpdate, session: SessionDep, admin: AdminUser
) -> PlayerAdminOut:
    """Правка ФИО и даты рождения (ТЗ, 4.3). Признак «легионер» меняется отдельным эндпоинтом."""
    data = payload.model_dump(exclude_unset=True)
    player = await players.update_player(session, player_id, data, actor_id=admin.id)
    result = PlayerAdminOut.model_validate(player)
    await session.commit()
    return result


@router.put(
    "/{player_id}/legionnaire",
    response_model=PlayerAdminOut,
    responses=_ERRORS,
    summary="Изменить признак «легионер»",
)
async def set_legionnaire(
    player_id: int, payload: LegionnaireUpdate, session: SessionDep, admin: AdminUser
) -> PlayerAdminOut:
    """Отметка легионера с проверкой лимита команды (ТЗ, 6.8)."""
    player = await legionnaires.set_legionnaire(
        session, player_id, payload.is_legionnaire, actor_id=admin.id
    )
    result = PlayerAdminOut.model_validate(player)
    await session.commit()
    return result


@router.put(
    "/{player_id}/photo",
    response_model=MediaFileOut,
    responses=_ERRORS,
    summary="Загрузить фото игрока",
)
async def upload_photo(
    player_id: int, session: SessionDep, admin: AdminUser, file: UploadFile = File(...)
) -> MediaFileOut:
    """Фото JPG/PNG/WebP до 5 МБ; старый файл удаляется после commit (ТЗ, 6.10)."""
    stored = await files.set_player_photo(session, player_id, file.file, actor_id=admin.id)
    await session.commit()
    files.delete_media(stored.old_path)
    return MediaFileOut(url=stored.url)


@router.delete(
    "/{player_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
    summary="Удалить игрока без истории",
)
async def delete_player(player_id: int, session: SessionDep, admin: AdminUser) -> Response:
    """Удаление игрока без членств, составов, событий, MVP, наград и заявок (задача 3.7).

    Иначе 409 `IN_USE`. Отметка капитана у команды снимается; фото удаляется после commit.
    """
    old_photo_url = await players.delete_player(session, player_id, actor_id=admin.id)
    await session.commit()
    files.delete_media(files.media_relative_path(old_photo_url))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
