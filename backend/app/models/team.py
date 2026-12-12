from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.base import EXTERNAL_ID_LENGTH, TimestampMixin
from app.models.player import Player


class Team(TimestampMixin, Base):
    __tablename__ = "team"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    short_name: Mapped[str] = mapped_column(String(50))
    logo_url: Mapped[str | None] = mapped_column(String(500))
    # Общее фото команды (необязательно)
    photo_url: Mapped[str | None] = mapped_column(String(500))
    # Капитан хранится в команде и может не состоять в ней (ТЗ, 4.2).
    # unique: игрок может быть капитаном только одной команды.
    captain_player_id: Mapped[int | None] = mapped_column(
        ForeignKey("player.id", ondelete="SET NULL"), unique=True
    )
    external_id: Mapped[str | None] = mapped_column(String(EXTERNAL_ID_LENGTH), unique=True)

    captain: Mapped[Player | None] = relationship(lazy="raise")
