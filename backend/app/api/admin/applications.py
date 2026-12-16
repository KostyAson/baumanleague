"""Панель админа: заявки на игроков (ТЗ, разделы 6.1–6.3, 6.9, 10; задача 4.6).

Доступ только для роли `admin`. Список и страница заявки с возможными дублями и документами,
подтверждение и отклонение с причиной, загрузка фото нового игрока, скачивание документов заявки.

Подача и отмена заявки админом, согласие и отказ за прежнюю команду
(`POST /admin/applications`, `/cancel`, `/consent`, `/decline`) — задачи 3.10, 3.11 плана
исправлений. Загрузка фото нового игрока (`PUT /admin/applications/{id}/photo`) — задача 4.2.
"""

from fastapi import APIRouter, File, Query, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import AdminUser, PaginationDep, SessionDep
from app.core.errors import AppError, NotFoundError
from app.models.enums import ApplicationStatus, ApplicationType
from app.schemas.application import (
    AdminApplicationCreate,
    ApplicationDeclineRequest,
    ApplicationDetail,
    ApplicationDocumentOut,
    ApplicationListItem,
    ApplicationRejectRequest,
)
from app.schemas.common import ErrorResponse, MediaFileOut, Page
from app.schemas.player import PlayerAdminOut
from app.schemas.season import PlayerRef, SeasonListItem, TeamRef
from app.services import application_decisions, applications, files, players

router = APIRouter(prefix="/admin/applications", tags=["admin: applications"])

_ERRORS = {
    400: {"model": ErrorResponse, "description": "Некорректные данные"},
    404: {"model": ErrorResponse, "description": "Заявка, игрок или документ не найдены"},
    409: {"model": ErrorResponse, "description": "По заявке уже принято решение или конфликт"},
    422: {"model": ErrorResponse, "description": "Ошибка валидации"},
}


def _to_list_item(row: applications.ApplicationRow) -> ApplicationListItem:
    """Представление заявки для списка и страницы заявки (задача 4.6)."""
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


async def _application_detail(
    session: SessionDep, application_id: int
) -> ApplicationDetail:
    """Заявка, возможные дубли игрока и документы (ТЗ, 6.2, 6.9)."""
    row = await applications.get_application_row(session, application_id)
    base = _to_list_item(row)
    duplicates = []
    if row.application.type == ApplicationType.NEW_PLAYER:
        duplicates = await players.find_duplicate_players(
            session,
            row.application.new_last_name or "",
            row.application.new_first_name or "",
            row.application.new_birth_date,
            row.application.new_middle_name,
        )
    documents = await files.list_application_documents(session, application_id)
    return ApplicationDetail(
        **base.model_dump(),
        duplicates=[PlayerAdminOut.model_validate(player) for player in duplicates],
        documents=[ApplicationDocumentOut.model_validate(document) for document in documents],
    )


@router.get("", response_model=Page[ApplicationListItem], summary="Список заявок")
async def list_applications(
    session: SessionDep,
    _: AdminUser,
    pagination: PaginationDep,
    status: ApplicationStatus | None = Query(default=None, description="Статус заявки"),
    application_type: ApplicationType | None = Query(
        default=None, alias="type", description="Тип заявки"
    ),
    team: int | None = Query(default=None, description="Команда, подавшая заявку"),
    season: int | None = Query(default=None, description="Сезон"),
) -> Page[ApplicationListItem]:
    """Заявки с фильтрами по статусу, типу, команде и сезону (ТЗ, 6.1–6.3)."""
    rows, total = await applications.list_applications(
        session,
        status=status,
        application_type=application_type,
        team_id=team,
        season_id=season,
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
    "",
    response_model=ApplicationListItem,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Подать заявку за команду",
)
async def submit_application(
    payload: AdminApplicationCreate, session: SessionDep, admin: AdminUser
) -> ApplicationListItem:
    """Заявка за команду от имени админа (задача 3.10): окно не проверяется, автор — админ.

    Фото нового игрока загружается отдельно — `PUT /admin/applications/{id}/photo` (задача 4.2).
    """
    application = await applications.submit_application(
        session,
        team_id=payload.team_id,
        application_type=payload.type,
        created_by=admin.id,
        player_id=payload.player_id,
        last_name=payload.last_name,
        first_name=payload.first_name,
        middle_name=payload.middle_name,
        birth_date=payload.birth_date,
        is_legionnaire=payload.is_legionnaire,
        check_window=False,
    )
    row = await applications.get_application_row(session, application.id)
    result = _to_list_item(row)
    await session.commit()
    return result


@router.post(
    "/{application_id}/cancel",
    response_model=ApplicationListItem,
    responses=_ERRORS,
    summary="Отменить заявку (админ)",
)
async def cancel_application(
    application_id: int, session: SessionDep, admin: AdminUser
) -> ApplicationListItem:
    """Отмена заявки админом, пока нет решения (задача 3.10). Фото заявки удаляется (4.2)."""
    application = await applications.cancel_application(
        session, application_id, team_id=None, actor_id=admin.id
    )
    photo_path = await files.remove_application_photo(session, application, actor_id=admin.id)
    row = await applications.get_application_row(session, application.id)
    result = _to_list_item(row)
    await session.commit()
    files.delete_media(photo_path)
    return result


@router.put(
    "/{application_id}/photo",
    response_model=MediaFileOut,
    responses=_ERRORS,
    summary="Загрузить фото нового игрока в заявке",
)
async def upload_photo(
    application_id: int,
    session: SessionDep,
    admin: AdminUser,
    file: UploadFile = File(...),
) -> MediaFileOut:
    """Фото JPG/PNG/WebP до 5 МБ только для заявки `new_player`, пока она не рассмотрена (4.2).

    Прежний файл удаляется после commit. Произвольный URL передать нельзя: фото задаётся файлом.
    """
    stored = await files.set_application_photo(
        session, application_id, file.file, actor_id=admin.id
    )
    await session.commit()
    files.delete_media(stored.old_path)
    return MediaFileOut(url=stored.url)


@router.post(
    "/{application_id}/consent",
    response_model=ApplicationListItem,
    responses=_ERRORS,
    summary="Согласие за прежнюю команду (сразу проводит переход)",
)
async def consent_transfer(
    application_id: int, session: SessionDep, admin: AdminUser
) -> ApplicationListItem:
    """Согласие админа за прежнюю команду: проводит переход (задача 3.11)."""
    application = await applications.get_application(session, application_id)
    if application.from_team_id is None:
        raise AppError("NOT_A_TRANSFER", "Согласие запрашивается только по заявкам на переход")
    result_application = await application_decisions.consent_transfer(
        session, application_id, team_id=application.from_team_id, actor_id=admin.id
    )
    row = await applications.get_application_row(session, result_application.id)
    result = _to_list_item(row)
    await session.commit()
    return result


@router.post(
    "/{application_id}/decline",
    response_model=ApplicationListItem,
    responses=_ERRORS,
    summary="Отказ за прежнюю команду",
)
async def decline_transfer(
    application_id: int,
    payload: ApplicationDeclineRequest,
    session: SessionDep,
    admin: AdminUser,
) -> ApplicationListItem:
    """Отказ админа за прежнюю команду: заявка переходит к решению админа (задача 3.11)."""
    application = await applications.get_application(session, application_id)
    if application.from_team_id is None:
        raise AppError("NOT_A_TRANSFER", "Отказ запрашивается только по заявкам на переход")
    result_application = await application_decisions.decline_transfer(
        session,
        application_id,
        team_id=application.from_team_id,
        actor_id=admin.id,
        comment=payload.comment,
    )
    row = await applications.get_application_row(session, result_application.id)
    result = _to_list_item(row)
    await session.commit()
    return result


@router.get(
    "/{application_id}",
    response_model=ApplicationDetail,
    responses=_ERRORS,
    summary="Заявка с возможными дублями и документами",
)
async def get_application(
    application_id: int, session: SessionDep, _: AdminUser
) -> ApplicationDetail:
    """Страница заявки: данные нового игрока, дубли и документы (ТЗ, 6.2, 6.6)."""
    return await _application_detail(session, application_id)


@router.post(
    "/{application_id}/approve",
    response_model=ApplicationDetail,
    responses=_ERRORS,
    summary="Подтвердить заявку",
)
async def approve_application(
    application_id: int, session: SessionDep, admin: AdminUser
) -> ApplicationDetail:
    """Подтверждение заявки админом: проведение в одной транзакции (ТЗ, 6.3, 6.5)."""
    await application_decisions.approve_application(
        session, application_id, actor_id=admin.id
    )
    result = await _application_detail(session, application_id)
    await session.commit()
    return result


@router.post(
    "/{application_id}/reject",
    response_model=ApplicationDetail,
    responses=_ERRORS,
    summary="Отклонить заявку с причиной",
)
async def reject_application(
    application_id: int,
    payload: ApplicationRejectRequest,
    session: SessionDep,
    admin: AdminUser,
) -> ApplicationDetail:
    """Отклонение заявки админом с причиной (ТЗ, 6.3). Фото заявки удаляется (задача 4.2)."""
    reason = payload.reason.strip()
    if not reason:
        raise AppError("VALIDATION_ERROR", "Укажите причину отказа")
    application = await application_decisions.reject_application(
        session, application_id, actor_id=admin.id, reason=reason
    )
    photo_path = await files.remove_application_photo(session, application, actor_id=admin.id)
    result = await _application_detail(session, application_id)
    await session.commit()
    files.delete_media(photo_path)
    return result


@router.get(
    "/{application_id}/documents/{document_id}",
    response_class=FileResponse,
    responses=_ERRORS,
    summary="Скачать документ заявки",
)
async def download_document(
    application_id: int, document_id: int, session: SessionDep, admin: AdminUser
) -> FileResponse:
    """Документ заявки доступен только админу и подавшей команде (ТЗ, 6.9)."""
    download = await files.get_document_for_download(session, document_id, admin)
    if download.document.application_id != application_id:
        raise NotFoundError("Документ не найден", code="DOCUMENT_NOT_FOUND")
    return FileResponse(
        path=download.path,
        filename=download.document.original_name,
        media_type=download.document.mime_type,
    )

