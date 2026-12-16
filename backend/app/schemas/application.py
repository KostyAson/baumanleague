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


# --- Схемы панели капитана (ТЗ, 6.1–6.3, 6.8; задача 4.10) ------------------------------------


class ApplicationCreate(BaseModel):
    """Подача заявки командой (ТЗ, 6.1; задача 4.10).

    Для `new_player` заполняются ФИО, дата рождения и признак «легионер»; для `return` и
    `transfer` — `player_id`. Проверки (окно, статус игрока, лимит легионеров) выполняет сервис.

    Фото нового игрока передаётся не ссылкой, а файлом: `PUT /captain/applications/{id}/photo`
    или `PUT /admin/applications/{id}/photo` (задача 4.2).
    """

    type: ApplicationType
    player_id: int | None = None
    last_name: str | None = None
    first_name: str | None = None
    middle_name: str | None = None
    birth_date: date | None = None
    is_legionnaire: bool = False


class LegionnaireSlotOut(BaseModel):
    """Состояние лимита легионеров команды для интерфейса (ТЗ, 6.8; задача 4.10).

    `can_apply = false` — у команды уже есть легионер или нерассмотренная заявка на легионера,
    кнопка подачи блокируется.
    """

    has_legionnaire: bool
    has_pending_application: bool
    can_apply: bool


class TransferDeclineRequest(BaseModel):
    """Отказ прежней команды от перехода с необязательным комментарием (ТЗ, 6.3)."""

    comment: str | None = None


# --- Схемы панели админа для заявок (задачи 3.10, 3.11) --------------------------------------


class AdminApplicationCreate(ApplicationCreate):
    """Подача заявки админом за команду (задача 3.10). `team_id` — команда, подавшая заявку.

    Остальные поля — как у `ApplicationCreate`; трансферное окно админ не проверяет.
    """

    team_id: int


class ApplicationDeclineRequest(BaseModel):
    """Отказ админа за прежнюю команду с необязательным комментарием (задача 3.11)."""

    comment: str | None = None
