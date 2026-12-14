"""Панель админа: журнал аудита (ТЗ, разделы 4.3, 10; задача 4.2).

Доступ только для роли `admin`. Записи журнала с фильтрами по пользователю, сущности, действию
и датам, свежие сверху.
"""

from datetime import date

from fastapi import APIRouter, Query

from app.api.deps import AdminUser, PaginationDep, SessionDep
from app.schemas.audit import AuditLogOut
from app.schemas.common import Page
from app.services import audit as audit_service

router = APIRouter(prefix="/admin/audit", tags=["admin: audit"])


@router.get("", response_model=Page[AuditLogOut], summary="Журнал аудита")
async def list_audit_logs(
    session: SessionDep,
    _: AdminUser,
    pagination: PaginationDep,
    user_id: int | None = Query(default=None, description="Автор изменения"),
    entity: str | None = Query(default=None, description="Сущность (например, team)"),
    action: str | None = Query(default=None, description="Действие (например, team.create)"),
    date_from: date | None = Query(default=None, description="Дата от (включительно)"),
    date_to: date | None = Query(default=None, description="Дата до (включительно)"),
) -> Page[AuditLogOut]:
    """Журнал изменений (ТЗ, 4.3) с фильтрами по пользователю, сущности, действию и датам."""
    items, total = await audit_service.list_audit_logs(
        session,
        user_id=user_id,
        entity=entity,
        action=action,
        date_from=date_from,
        date_to=date_to,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return Page[AuditLogOut](
        items=[AuditLogOut.model_validate(entry) for entry in items],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )
