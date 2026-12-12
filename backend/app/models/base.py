from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Enum, func
from sqlalchemy.orm import Mapped, mapped_column

EXTERNAL_ID_LENGTH = 100


class TimestampMixin:
    """`created_at` и `updated_at` есть у всех таблиц (ТЗ, раздел 9)."""

    # Значение updated_at генерирует БД, поэтому забираем его сразу (RETURNING), а не лениво:
    # в async-сессии ленивая подгрузка атрибута невозможна.
    __mapper_args__ = {"eager_defaults": True}

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


def str_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    """Enum, хранящийся строкой + CHECK-ограничение (проще мигрировать, чем нативный тип PostgreSQL).

    Имя ограничения получается из naming convention: `ck_<таблица>_<name>`.
    """
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        validate_strings=True,
        values_callable=lambda members: [member.value for member in members],
    )
