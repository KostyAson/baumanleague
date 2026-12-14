"""Панель админа: игроки (ТЗ, разделы 4.3, 6.2, 6.8, 6.10, 10; задача 4.5).

Доступ только для роли `admin`. Создание игрока без заявки (с поиском дублей), правка ФИО и
даты рождения, признак «легионер» и фото. Каждое изменение пишется в аудит.
"""

from fastapi import APIRouter, File, UploadFile, status

from app.api.deps import AdminUser, SessionDep
from app.schemas.common import ErrorResponse, MediaFileOut
from app.schemas.player import (
    CreatedPlayerOut,
    LegionnaireUpdate,
    PlayerAdminOut,
    PlayerCreate,
    PlayerUpdate,
)
from app.services import files, legionnaires, players

router = APIRouter(prefix="/admin/players", tags=["admin: players"])

_ERRORS = {
    400: {"model": ErrorResponse, "description": "Некорректные данные"},
    404: {"model": ErrorResponse, "description": "Игрок не найден"},
    409: {"model": ErrorResponse, "description": "Конфликт (лимит легионеров)"},
    422: {"model": ErrorResponse, "description": "Ошибка валидации или файла"},
}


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
