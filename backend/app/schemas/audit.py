"""Схемы журнала аудита для панели админа (ТЗ, разделы 4.3, 10; задача 4.2)."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class AuditLogOut(BaseModel):
    """Запись журнала аудита: кто, что и когда изменил (ТЗ, 4.3)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None = None
    action: str
    entity: str
    entity_id: int | None = None
    diff: dict[str, Any] | None = None
    created_at: datetime
