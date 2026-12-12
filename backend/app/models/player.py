from datetime import date

from sqlalchemy import Index, String, false
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import EXTERNAL_ID_LENGTH, TimestampMixin


class Player(TimestampMixin, Base):
    __tablename__ = "player"

    id: Mapped[int] = mapped_column(primary_key=True)
    last_name: Mapped[str] = mapped_column(String(100))
    first_name: Mapped[str] = mapped_column(String(100))
    middle_name: Mapped[str | None] = mapped_column(String(100))
    birth_date: Mapped[date | None]
    photo_url: Mapped[str | None] = mapped_column(String(500))
    # Легионер — игрок, не связанный с МГТУ. Публично не показывается (ТЗ, раздел 14)
    is_legionnaire: Mapped[bool] = mapped_column(default=False, server_default=false())
    external_id: Mapped[str | None] = mapped_column(String(EXTERNAL_ID_LENGTH), unique=True)

    # Поиск возможных дублей при заявке new_player (ТЗ, 6.2): ФИО + дата рождения
    __table_args__ = (Index("ix_player_name_birth", "last_name", "first_name", "birth_date"),)
