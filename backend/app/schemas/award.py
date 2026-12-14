"""Схемы ручных личных наград игроков для панели админа (ТЗ, раздел 7; задача 4.8).

Автоматические награды (лучший бомбардир и т.п.) считаются «на лету» в `services/awards.py`
и не хранятся. Здесь — только ручные записи `player_award`, которые ведёт админ.
"""

from pydantic import BaseModel, ConfigDict


class PlayerAwardOut(BaseModel):
    """Ручная личная награда игрока (ТЗ, 7)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    award_type_id: int
    season_id: int
    player_id: int
    tournament_id: int | None = None
    team_id: int | None = None


class PlayerAwardCreate(BaseModel):
    """Создание ручной награды. Турнир и команда необязательны."""

    award_type_id: int
    season_id: int
    player_id: int
    tournament_id: int | None = None
    team_id: int | None = None


class PlayerAwardUpdate(BaseModel):
    """Правка ручной награды. `tournament_id` и `team_id` можно снять (`null`)."""

    award_type_id: int | None = None
    season_id: int | None = None
    player_id: int | None = None
    tournament_id: int | None = None
    team_id: int | None = None
