"""Журнал аудита: каждое изменение данных пишется в `audit_log` (ТЗ, разделы 4.3, 11)."""

from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog


async def log_action(
    session: AsyncSession,
    user_id: int | None,
    action: str,
    entity: str,
    entity_id: int | None = None,
    diff: dict[str, Any] | None = None,
) -> AuditLog:
    """Добавляет запись в рамках текущей транзакции: откат изменения откатывает и запись."""
    entry = AuditLog(user_id=user_id, action=action, entity=entity, entity_id=entity_id, diff=diff)
    session.add(entry)
    await session.flush()
    return entry


async def list_audit_logs(
    session: AsyncSession,
    *,
    user_id: int | None = None,
    entity: str | None = None,
    action: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[AuditLog], int]:
    """Записи журнала аудита для панели админа (ТЗ, 4.3): фильтры и пагинация, свежие сверху.

    `date_from`/`date_to` — границы по календарным дням (`created_at` в поясе БД), обе включительно.
    """
    conditions: list = []
    if user_id is not None:
        conditions.append(AuditLog.user_id == user_id)
    if entity:
        conditions.append(AuditLog.entity == entity)
    if action:
        conditions.append(AuditLog.action == action)
    if date_from is not None:
        conditions.append(AuditLog.created_at >= date_from)
    if date_to is not None:
        conditions.append(AuditLog.created_at < date_to + timedelta(days=1))

    order = (AuditLog.created_at.desc(), AuditLog.id.desc())
    items = list(
        await session.scalars(
            select(AuditLog).where(*conditions).order_by(*order).limit(limit).offset(offset)
        )
    )
    total = await session.scalar(select(func.count()).select_from(AuditLog).where(*conditions))
    return items, total or 0
