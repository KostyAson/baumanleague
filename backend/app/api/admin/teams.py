"""Панель админа: команды и их аккаунты (ТЗ, разделы 4.1, 4.2, 6.10, 10; задача 4.4).

Доступ только для роли `admin`. Команда и аккаунт капитана создаются одной транзакцией; логин
и пароль показываются один раз — при создании и при сбросе пароля. Логотип и общее фото
загружаются в публичную папку `media`, старый файл удаляется после успешного commit.
"""

from fastapi import APIRouter, File, Response, UploadFile, status

from app.api.deps import AdminUser, SessionDep
from app.schemas.common import ErrorResponse, MediaFileOut
from app.schemas.team import (
    CreatedTeamOut,
    TeamAccountOut,
    TeamAdminOut,
    TeamCaptainUpdate,
    TeamCreate,
    TeamUpdate,
)
from app.schemas.user import PasswordOut
from app.services import files
from app.services import teams as teams_service

router = APIRouter(prefix="/admin/teams", tags=["admin: teams"])

_ERRORS = {
    400: {"model": ErrorResponse, "description": "Некорректные данные"},
    404: {"model": ErrorResponse, "description": "Команда, игрок или аккаунт не найдены"},
    409: {"model": ErrorResponse, "description": "Конфликт (капитан другой команды)"},
    422: {"model": ErrorResponse, "description": "Ошибка валидации или файла"},
}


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

