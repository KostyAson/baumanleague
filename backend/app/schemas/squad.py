"""Схемы прямых операций админа с составами (ТЗ, разделы 6.4, 6.5, 6.8; задача 4.5).

Админ может добавлять, переводить и исключать игроков без заявки и без проверки трансферного
окна. Каждая операция выполняется сервисами `services/squads.py` и пишется в аудит.
"""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import JoinedVia, LeftVia


class SquadAddRequest(BaseModel):
    """Включение свободного агента в команду (ТЗ, 6.5)."""

    player_id: int
    team_id: int
    shirt_number: int | None = None


class SquadTransferRequest(BaseModel):
    """Переход игрока из команды в команду без статуса свободного агента (ТЗ, 6.5)."""

    player_id: int
    to_team_id: int
    shirt_number: int | None = None


class SquadReleaseRequest(BaseModel):
    """Исключение игрока из состава (ТЗ, 6.4)."""

    player_id: int


class SquadUndoReleaseRequest(BaseModel):
    """Отмена исключения (ТЗ, 6.4)."""

    player_id: int


class ShirtNumberUpdate(BaseModel):
    """Номер игрока в заявке команды. `None` очищает номер (ТЗ, раздел 5, п. 7).

    Диапазон 0..999 — как ограничение БД `squad_membership.shirt_number` (задача 4.6).
    """

    shirt_number: int | None = Field(default=None, ge=0, le=999)


class MembershipOut(BaseModel):
    """Членство игрока в команде (ТЗ, раздел 9)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    player_id: int
    team_id: int
    season_id: int
    joined_on: date
    left_on: date | None = None
    joined_via: JoinedVia
    left_via: LeftVia | None = None
    shirt_number: int | None = None
