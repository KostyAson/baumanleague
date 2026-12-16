"""Панель капитана: заявки и входящие запросы на переход (ТЗ, 6.1–6.3, 6.8, 6.9, 10; задача 4.10).

Доступ только для аккаунта команды (зависимость `CaptainTeam`). Команда подаёт заявки `new_player`,
`return` и `transfer`, отменяет их, прикладывает документы, загружает фото нового игрока
(`PUT /captain/applications/{id}/photo`, задача 4.2) и отвечает на входящие переходы.
"""

from fastapi import APIRouter, File, Query, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import CaptainTeam, CurrentUser, PaginationDep, SessionDep
from app.core.errors import NotFoundError, PermissionDeniedError
from app.models.enums import ApplicationStatus, ApplicationType
from app.schemas.application import (
    ApplicationCreate,
    ApplicationDocumentOut,
    ApplicationListItem,
    LegionnaireSlotOut,
    TransferDeclineRequest,
)
from app.schemas.common import ErrorResponse, MediaFileOut, Page
from app.schemas.player import PlayerSearchItem
from app.schemas.season import PlayerRef, SeasonListItem, TeamRef
from app.services import application_decisions, applications, files, legionnaires, queries

router = APIRouter(prefix="/captain", tags=["captain: applications"])

_ERRORS = {
    400: {"model": ErrorResponse, "description": "Некорректные данные"},
    403: {"model": ErrorResponse, "description": "Это не заявка/запрос вашей команды"},
    404: {"model": ErrorResponse, "description": "Заявка, игрок или документ не найдены"},
    409: {"model": ErrorResponse, "description": "Конфликт: окно закрыто, статус игрока, лимит легионеров"},
    422: {"model": ErrorResponse, "description": "Ошибка валидации или файла"},
}


def _to_list_item(row: applications.ApplicationRow) -> ApplicationListItem:
    """Представление заявки для списков панели капитана (задача 4.10)."""
    application = row.application
    return ApplicationListItem(
        id=application.id,
        type=application.type,
        status=application.status,
        season=SeasonListItem.model_validate(row.season),
        team=TeamRef.model_validate(row.team),
        from_team=TeamRef.model_validate(row.from_team) if row.from_team else None,
        player=PlayerRef.model_validate(row.player) if row.player else None,
        new_last_name=application.new_last_name,
        new_first_name=application.new_first_name,
        new_middle_name=application.new_middle_name,
        new_birth_date=application.new_birth_date,
        new_photo_url=application.new_photo_url,
        new_is_legionnaire=application.new_is_legionnaire,
        created_by=application.created_by,
        created_at=application.created_at,
        consent_by=application.consent_by,
        consent_at=application.consent_at,
        consent_comment=application.consent_comment,
        reviewed_by=application.reviewed_by,
        reviewed_at=application.reviewed_at,
        reject_reason=application.reject_reason,
    )


async def _own_application(session: SessionDep, team, application_id: int):
    """Заявка должна принадлежать команде аккаунта (ТЗ, 4.3)."""
    application = await applications.get_application(session, application_id)
    if application.team_id != team.id:
        raise PermissionDeniedError("Это не заявка вашей команды")
    return application


@router.get(
    "/applications", response_model=Page[ApplicationListItem], summary="Заявки своей команды"
)
async def list_my_applications(
    session: SessionDep,
    team: CaptainTeam,
    pagination: PaginationDep,
    status: ApplicationStatus | None = Query(default=None, description="Статус заявки"),
    application_type: ApplicationType | None = Query(
        default=None, alias="type", description="Тип заявки"
    ),
) -> Page[ApplicationListItem]:
    """Заявки, поданные командой аккаунта (ТЗ, 6.1–6.3; задача 4.10)."""
    rows, total = await applications.list_applications(
        session,
        team_id=team.id,
        status=status,
        application_type=application_type,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return Page[ApplicationListItem](
        items=[_to_list_item(row) for row in rows],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.post(
    "/applications",
    response_model=ApplicationListItem,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Подать заявку на игрока",
)
async def submit_application(
    payload: ApplicationCreate, session: SessionDep, user: CurrentUser, team: CaptainTeam
) -> ApplicationListItem:
    """Заявка `new_player`, `return` или `transfer` (ТЗ, 6.1–6.3; задача 4.10).

    Фото нового игрока загружается отдельно — `PUT /captain/applications/{id}/photo` (задача 4.2).
    """
    application = await applications.submit_application(
        session,
        team_id=team.id,
        application_type=payload.type,
        created_by=user.id,
        player_id=payload.player_id,
        last_name=payload.last_name,
        first_name=payload.first_name,
        middle_name=payload.middle_name,
        birth_date=payload.birth_date,
        is_legionnaire=payload.is_legionnaire,
    )
    row = await applications.get_application_row(session, application.id)
    result = _to_list_item(row)
    await session.commit()
    return result


@router.post(
    "/applications/{application_id}/cancel",
    response_model=ApplicationListItem,
    responses=_ERRORS,
    summary="Отменить свою заявку",
)
async def cancel_application(
    application_id: int, session: SessionDep, user: CurrentUser, team: CaptainTeam
) -> ApplicationListItem:
    """Отмена, пока по заявке нет решения (ТЗ, 6.3). Фото заявки удаляется (задача 4.2)."""
    application = await applications.cancel_application(
        session, application_id, team_id=team.id, actor_id=user.id
    )
    photo_path = await files.remove_application_photo(session, application, actor_id=user.id)
    row = await applications.get_application_row(session, application.id)
    result = _to_list_item(row)
    await session.commit()
    files.delete_media(photo_path)
    return result


@router.put(
    "/applications/{application_id}/photo",
    response_model=MediaFileOut,
    responses=_ERRORS,
    summary="Загрузить фото нового игрока в заявке",
)
async def upload_photo(
    application_id: int,
    session: SessionDep,
    user: CurrentUser,
    team: CaptainTeam,
    file: UploadFile = File(...),
) -> MediaFileOut:
    """Фото JPG/PNG/WebP до 5 МБ только для заявки `new_player`, пока она не рассмотрена (4.2).

    Прежний файл удаляется после commit. Произвольный URL передать нельзя: фото задаётся файлом.
    """
    await _own_application(session, team, application_id)
    stored = await files.set_application_photo(
        session, application_id, file.file, actor_id=user.id
    )
    await session.commit()
    files.delete_media(stored.old_path)
    return MediaFileOut(url=stored.url)


@router.post(
    "/applications/{application_id}/documents",
    response_model=ApplicationDocumentOut,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Приложить документ к заявке",
)
async def upload_document(
    application_id: int,
    session: SessionDep,
    user: CurrentUser,
    team: CaptainTeam,
    file: UploadFile = File(...),
) -> ApplicationDocumentOut:
    """PDF/JPG/PNG до 10 МБ, до 5 файлов; только к своей заявке (ТЗ, 6.9)."""
    await _own_application(session, team, application_id)
    document = await files.add_application_document(
        session,
        application_id,
        filename=file.filename or "document",
        stream=file.file,
        actor_id=user.id,
    )
    result = ApplicationDocumentOut.model_validate(document)
    await session.commit()
    return result


@router.get(
    "/applications/{application_id}/documents/{document_id}",
    response_class=FileResponse,
    responses=_ERRORS,
    summary="Скачать документ заявки",
)
async def download_document(
    application_id: int, document_id: int, session: SessionDep, user: CurrentUser, team: CaptainTeam
) -> FileResponse:
    """Документ доступен только своей команде и админу (ТЗ, 6.9)."""
    await _own_application(session, team, application_id)
    download = await files.get_document_for_download(session, document_id, user)
    if download.document.application_id != application_id:
        raise NotFoundError("Документ не найден", code="DOCUMENT_NOT_FOUND")
    return FileResponse(
        path=download.path,
        filename=download.document.original_name,
        media_type=download.document.mime_type,
    )


@router.get(
    "/team/legionnaire-slot",
    response_model=LegionnaireSlotOut,
    summary="Лимит легионеров для интерфейса",
)
async def get_legionnaire_slot(session: SessionDep, team: CaptainTeam) -> LegionnaireSlotOut:
    """Состояние лимита легионеров: можно ли подать заявку на легионера (ТЗ, 6.8)."""
    slot = await legionnaires.get_legionnaire_slot(session, team.id)
    return LegionnaireSlotOut(
        has_legionnaire=slot.has_legionnaire,
        has_pending_application=slot.has_pending_application,
        can_apply=slot.can_apply,
    )


@router.get(
    "/players/search", response_model=Page[PlayerSearchItem], summary="Поиск игроков для заявок"
)
async def search_players(
    session: SessionDep,
    _: CaptainTeam,
    pagination: PaginationDep,
    q: str | None = Query(default=None, description="Поиск по ФИО"),
) -> Page[PlayerSearchItem]:
    """Игроки для заявок `return` и `transfer` (ТЗ, 6.2): команда, «свободный агент», легионер."""
    rows, total = await queries.search_players_for_application(
        session, search=q, limit=pagination.limit, offset=pagination.offset
    )
    return Page[PlayerSearchItem](
        items=[
            PlayerSearchItem(
                player=PlayerRef.model_validate(row.player),
                team=TeamRef.model_validate(row.team) if row.team else None,
                is_free_agent=row.is_free_agent,
                is_legionnaire=row.player.is_legionnaire,
                photo_url=row.player.photo_url,
                birth_date=row.player.birth_date,
            )
            for row in rows
        ],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get(
    "/transfer-requests",
    response_model=Page[ApplicationListItem],
    summary="Входящие запросы на переход",
)
async def list_transfer_requests(
    session: SessionDep,
    team: CaptainTeam,
    pagination: PaginationDep,
    status_filter: ApplicationStatus = Query(
        default=ApplicationStatus.AWAITING_CONSENT,
        alias="status",
        description="Статус заявки на переход",
    ),
) -> Page[ApplicationListItem]:
    """Заявки на переход, где прежняя команда — команда аккаунта (ТЗ, 6.3; задача 4.10)."""
    rows, total = await applications.list_applications(
        session,
        from_team_id=team.id,
        application_type=ApplicationType.TRANSFER,
        status=status_filter,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return Page[ApplicationListItem](
        items=[_to_list_item(row) for row in rows],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.post(
    "/transfer-requests/{application_id}/consent",
    response_model=ApplicationListItem,
    responses=_ERRORS,
    summary="Согласие на переход игрока (сразу проводит переход)",
)
async def consent_transfer(
    application_id: int, session: SessionDep, user: CurrentUser, team: CaptainTeam
) -> ApplicationListItem:
    """Согласие прежней команды сразу проводит переход (ТЗ, 6.3)."""
    application = await application_decisions.consent_transfer(
        session, application_id, team_id=team.id, actor_id=user.id
    )
    row = await applications.get_application_row(session, application.id)
    result = _to_list_item(row)
    await session.commit()
    return result


@router.post(
    "/transfer-requests/{application_id}/decline",
    response_model=ApplicationListItem,
    responses=_ERRORS,
    summary="Отказ на переход игрока",
)
async def decline_transfer(
    application_id: int,
    payload: TransferDeclineRequest,
    session: SessionDep,
    user: CurrentUser,
    team: CaptainTeam,
) -> ApplicationListItem:
    """Отказ прежней команды: заявка переходит к админу (ТЗ, 6.3)."""
    application = await application_decisions.decline_transfer(
        session,
        application_id,
        team_id=team.id,
        actor_id=user.id,
        comment=payload.comment,
    )
    row = await applications.get_application_row(session, application.id)
    result = _to_list_item(row)
    await session.commit()
    return result
