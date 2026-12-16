"""Панель админа: команды и их аккаунты (ТЗ, разделы 4.1, 4.2, 6.10, 10; задача 4.4).

Доступ только для роли `admin`. Команда и аккаунт капитана создаются одной транзакцией; логин
и пароль показываются один раз — при создании и при сбросе пароля. Логотип и общее фото
загружаются в публичную папку `media`, старый файл удаляется после успешного commit.

Список команд с логином аккаунта, карточка команды, состав на сезон и удаление пустой команды
(`GET /admin/teams`, `GET /admin/teams/{id}`, `GET /admin/teams/{id}/squad`,
`DELETE /admin/teams/{id}`) — задачи 3.1, 3.3, 3.6 плана исправлений.
"""

from fastapi import APIRouter, File, Query, Response, UploadFile, status
from sqlalchemy import select

from app.api.deps import AdminUser, PaginationDep, SessionDep
from app.models import User
from app.schemas.common import ErrorResponse, MediaFileOut, Page
from app.schemas.season import DivisionRef, PlayerRef, SeasonListItem
from app.schemas.team import (
    CreatedTeamOut,
    TeamAccountOut,
    TeamAdminDetail,
    TeamAdminListItem,
    TeamAdminOut,
    TeamAdminSquad,
    TeamAdminSquadPlayer,
    TeamCaptainUpdate,
    TeamCreate,
    TeamUpdate,
)
from app.schemas.user import PasswordOut
from app.services import files, queries
from app.services import teams as teams_service
from app.services.seasons import get_current_season, get_season

router = APIRouter(prefix="/admin/teams", tags=["admin: teams"])

_ERRORS = {
    400: {"model": ErrorResponse, "description": "Некорректные данные"},
    404: {"model": ErrorResponse, "description": "Команда, игрок или аккаунт не найдены"},
    409: {"model": ErrorResponse, "description": "Конфликт (капитан другой команды, ссылки)"},
    422: {"model": ErrorResponse, "description": "Ошибка валидации или файла"},
}


def _team_squad_players(entries: list[queries.SquadEntry]) -> list[TeamAdminSquadPlayer]:
    """Игроки состава для панели админа (задача 3.3): членство, игрок, номер и способы."""
    return [
        TeamAdminSquadPlayer(
            membership_id=entry.membership.id,
            player=PlayerRef.model_validate(entry.player),
            shirt_number=entry.membership.shirt_number,
            photo_url=entry.player.photo_url,
            birth_date=entry.player.birth_date,
            is_legionnaire=entry.player.is_legionnaire,
            joined_on=entry.membership.joined_on,
            left_on=entry.membership.left_on,
            joined_via=entry.membership.joined_via,
            left_via=entry.membership.left_via,
        )
        for entry in entries
    ]


@router.get("", response_model=Page[TeamAdminListItem], summary="Список команд с аккаунтами")
async def list_teams(
    session: SessionDep,
    _: AdminUser,
    pagination: PaginationDep,
    search: str | None = Query(default=None, description="Поиск по названию"),
) -> Page[TeamAdminListItem]:
    """Команды с поиском по названию, логином аккаунта, блокировкой и капитаном (задача 3.1)."""
    rows, total = await queries.list_admin_teams(
        session, search=search, limit=pagination.limit, offset=pagination.offset
    )
    return Page[TeamAdminListItem](
        items=[
            TeamAdminListItem(
                **TeamAdminOut.model_validate(row.team).model_dump(),
                captain=PlayerRef.model_validate(row.captain) if row.captain else None,
                account_login=row.account.login if row.account else None,
                is_active=row.account.is_active if row.account else True,
            )
            for row in rows
        ],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/{team_id}",
    response_model=TeamAdminDetail,
    responses=_ERRORS,
    summary="Карточка команды: аккаунт, капитан, дивизион, состав",
)
async def get_team(team_id: int, session: SessionDep, _: AdminUser) -> TeamAdminDetail:
    """Команда, аккаунт, капитан, текущий дивизион и текущий состав (задача 3.1)."""
    team = await teams_service.get_team(session, team_id)
    account = await session.scalar(select(User).where(User.team_id == team.id))
    captain = await queries.get_team_captain(session, team)
    division = await queries.get_team_current_division(session, team.id)
    squad = await queries.get_active_squad(session, team.id)
    return TeamAdminDetail(
        **TeamAdminOut.model_validate(team).model_dump(),
        account=TeamAccountOut.model_validate(account) if account else None,
        captain=PlayerRef.model_validate(captain) if captain else None,
        division=DivisionRef.model_validate(division) if division else None,
        players=_team_squad_players(squad),
    )


@router.get(
    "/{team_id}/squad",
    response_model=TeamAdminSquad,
    responses=_ERRORS,
    summary="Состав команды на сезон с членством игроков",
)
async def get_team_squad(
    team_id: int,
    session: SessionDep,
    _: AdminUser,
    season: int | None = Query(default=None, description="Сезон; по умолчанию текущий"),
) -> TeamAdminSquad:
    """Состав команды с `membership_id`, датами и способами прихода и ухода (задача 3.3)."""
    await teams_service.get_team(session, team_id)
    season_obj = await (get_season(session, season) if season is not None else get_current_season(session))
    entries = await queries.list_team_memberships_for_season(session, team_id, season_obj.id)
    return TeamAdminSquad(
        season=SeasonListItem.model_validate(season_obj),
        players=_team_squad_players(entries),
    )


@router.post(
    "",
    response_model=CreatedTeamOut,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Создать команду и аккаунт (пароль показывается один раз)",
)
async def create_team(payload: TeamCreate, session: SessionDep, admin: AdminUser) -> CreatedTeamOut:
    """Создание команды и аккаунта `captain` одной транзакцией (ТЗ, 4.1)."""
    created = await teams_service.create_team(
        session,
        name=payload.name,
        short_name=payload.short_name,
        captain_player_id=payload.captain_player_id,
        external_id=payload.external_id,
        actor_id=admin.id,
    )
    result = CreatedTeamOut(
        **TeamAdminOut.model_validate(created.team).model_dump(),
        login=created.credentials.login,
        password=created.credentials.password,
    )
    await session.commit()
    return result


@router.patch(
    "/{team_id}",
    response_model=TeamAdminOut,
    responses=_ERRORS,
    summary="Правка названия команды",
)
async def update_team(
    team_id: int, payload: TeamUpdate, session: SessionDep, admin: AdminUser
) -> TeamAdminOut:
    """Правка названия и короткого названия (только админ). Логин аккаунта не меняется."""
    data = payload.model_dump(exclude_unset=True)
    team = await teams_service.update_team(session, team_id, actor_id=admin.id, **data)
    result = TeamAdminOut.model_validate(team)
    await session.commit()
    return result


@router.put(
    "/{team_id}/captain",
    response_model=TeamAdminOut,
    responses=_ERRORS,
    summary="Назначить, сменить или снять капитана",
)
async def set_captain(
    team_id: int, payload: TeamCaptainUpdate, session: SessionDep, admin: AdminUser
) -> TeamAdminOut:
    """Капитан может не состоять в команде и играть за другую (ТЗ, 4.2)."""
    team = await teams_service.set_captain(
        session, team_id, payload.player_id, actor_id=admin.id
    )
    result = TeamAdminOut.model_validate(team)
    await session.commit()
    return result


@router.post(
    "/{team_id}/account/reset-password",
    response_model=PasswordOut,
    responses=_ERRORS,
    summary="Сброс пароля аккаунта команды (пароль показывается один раз)",
)
async def reset_team_password(team_id: int, session: SessionDep, admin: AdminUser) -> PasswordOut:
    """Новый пароль показывается один раз, старые токены отзываются (ТЗ, 4.1, 11)."""
    credentials = await teams_service.reset_team_password(session, team_id, actor_id=admin.id)
    result = PasswordOut(login=credentials.login, password=credentials.password)
    await session.commit()
    return result


@router.post(
    "/{team_id}/account/block",
    response_model=TeamAccountOut,
    responses=_ERRORS,
    summary="Заблокировать аккаунт команды",
)
async def block_team_account(
    team_id: int, session: SessionDep, admin: AdminUser
) -> TeamAccountOut:
    """Блокировка аккаунта команды (ТЗ, 4.1)."""
    account = await teams_service.set_account_active(session, team_id, False, actor_id=admin.id)
    result = TeamAccountOut.model_validate(account)
    await session.commit()
    return result


@router.post(
    "/{team_id}/account/unblock",
    response_model=TeamAccountOut,
    responses=_ERRORS,
    summary="Разблокировать аккаунт команды",
)
async def unblock_team_account(
    team_id: int, session: SessionDep, admin: AdminUser
) -> TeamAccountOut:
    """Разблокировка аккаунта команды (ТЗ, 4.1)."""
    account = await teams_service.set_account_active(session, team_id, True, actor_id=admin.id)
    result = TeamAccountOut.model_validate(account)
    await session.commit()
    return result


@router.put(
    "/{team_id}/logo",
    response_model=MediaFileOut,
    responses=_ERRORS,
    summary="Загрузить логотип команды",
)
async def upload_logo(
    team_id: int, session: SessionDep, admin: AdminUser, file: UploadFile = File(...)
) -> MediaFileOut:
    """Логотип JPG/PNG/WebP до 5 МБ; старый файл удаляется после commit (ТЗ, 6.10)."""
    stored = await files.set_team_logo(session, team_id, file.file, actor_id=admin.id)
    await session.commit()
    files.delete_media(stored.old_path)
    return MediaFileOut(url=stored.url)


@router.put(
    "/{team_id}/photo",
    response_model=MediaFileOut,
    responses=_ERRORS,
    summary="Загрузить общее фото команды",
)
async def upload_photo(
    team_id: int, session: SessionDep, admin: AdminUser, file: UploadFile = File(...)
) -> MediaFileOut:
    """Общее фото JPG/PNG/WebP до 5 МБ; старый файл удаляется после commit (ТЗ, 6.10)."""
    stored = await files.set_team_photo(session, team_id, file.file, actor_id=admin.id)
    await session.commit()
    files.delete_media(stored.old_path)
    return MediaFileOut(url=stored.url)


@router.delete(
    "/{team_id}/photo",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
    summary="Удалить общее фото команды",
)
async def delete_photo(team_id: int, session: SessionDep, admin: AdminUser) -> Response:
    """Удаление общего фото; файл удаляется после commit (ТЗ, 6.10)."""
    old_path = await files.delete_team_photo(session, team_id, actor_id=admin.id)
    await session.commit()
    files.delete_media(old_path)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/{team_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
    summary="Удалить команду без истории",
)
async def delete_team(team_id: int, session: SessionDep, admin: AdminUser) -> Response:
    """Удаление команды без членств, матчей, турниров, наград и заявок (задача 3.6).

    Иначе 409 `IN_USE` со списком ссылок. Аккаунт команды удаляется каскадом.
    """
    await teams_service.delete_team(session, team_id, actor_id=admin.id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

