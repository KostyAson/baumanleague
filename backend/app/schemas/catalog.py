"""Схемы справочников для панели админа: дивизионы и площадки (ТЗ, 3.3, 3.7, 10; задача 4.3)."""

from pydantic import BaseModel, ConfigDict


class DivisionOut(BaseModel):
    """Дивизион (уровень лиги) в панели админа (ТЗ, 3.3)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    level: int


class DivisionCreate(BaseModel):
    """Создание дивизиона. Уровень уникален и не меньше 1 (ТЗ, 3.3)."""

    name: str
    level: int


class DivisionUpdate(BaseModel):
    """Правка дивизиона: название и уровень."""

    name: str | None = None
    level: int | None = None


class VenueOut(BaseModel):
    """Площадка в панели админа (ТЗ, 3.7)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    address: str | None = None


class VenueCreate(BaseModel):
    """Создание площадки."""

    name: str
    address: str | None = None


class VenueUpdate(BaseModel):
    """Правка площадки: название и адрес. `address: null` очищает адрес (ТЗ, 3.7)."""

    name: str | None = None
    address: str | None = None


# --- Типы наград (ТЗ, 7; задача 4.8) ----------------------------------------------------------


class AwardTypeOut(BaseModel):
    """Тип личной награды в панели админа (ТЗ, 7)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class AwardTypeCreate(BaseModel):
    """Создание типа награды. Название уникально."""

    name: str


class AwardTypeUpdate(BaseModel):
    """Правка названия типа награды."""

    name: str
