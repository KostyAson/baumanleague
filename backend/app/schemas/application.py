"""Схемы заявок для панели админа (ТЗ, разделы 6.1–6.3, 6.9; задача 4.6).

Список и страница заявки: данные нового игрока, найденные возможные дубли и документы.
Решение по заявке — подтверждение или отклонение с причиной.
"""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ApplicationStatus, ApplicationType
from app.schemas.player import PlayerAdminOut
from app.schemas.season import PlayerRef, SeasonListItem, TeamRef


class ApplicationDocumentOut(BaseModel):
    """Документ заявки без ссылки на файл: имя, тип и размер (ТЗ, 6.9)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    original_name: str
    mime_type: str
    size: int


class ApplicationListItem(BaseModel):
    """Заявка в списке панели админа (ТЗ, 6.1–6.3).

    У заявки `new_player` игрока ещё нет — заполнены поля `new_*`. У `transfer` заполнены
    `player` и `from_team`.
    """

    id: int
    type: ApplicationType
    status: ApplicationStatus
    season: SeasonListItem
    team: TeamRef
    from_team: TeamRef | None = None
    player: PlayerRef | None = None
    new_last_name: str | None = None
    new_first_name: str | None = None
    new_middle_name: str | None = None
    new_birth_date: date | None = None
    new_photo_url: str | None = None
    new_is_legionnaire: bool = False
    created_by: int | None = None
    created_at: datetime
    consent_by: int | None = None
    consent_at: datetime | None = None
    consent_comment: str | None = None
    reviewed_by: int | None = None
    reviewed_at: datetime | None = None
    reject_reason: str | None = None


class ApplicationDetail(ApplicationListItem):
    """Страница заявки: возможные дубли игрока и документы (ТЗ, 6.2, 6.9)."""

    duplicates: list[PlayerAdminOut]
    documents: list[ApplicationDocumentOut]


class ApplicationRejectRequest(BaseModel):
    """Отклонение заявки с причиной (ТЗ, 6.3)."""

    reason: str = Field(min_length=1)
