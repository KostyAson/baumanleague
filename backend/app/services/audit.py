"""Журнал аудита: каждое изменение данных пишется в `audit_log` (ТЗ, разделы 4.3, 11)."""

from typing import Any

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
