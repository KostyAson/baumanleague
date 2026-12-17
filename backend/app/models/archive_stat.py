"""Поправка статистики игрока из архива старого сайта (ТЗ, раздел 7).

Статистика профиля старого сайта расходится с суммой по протоколам из-за ошибок старого сайта.
Здесь хранится недостающая положительная разница (`max(0, профиль − протоколы)`) по шести
показателям. Прибавляется только к статистике «за всё время» (итог игрока и рейтинги без
фильтров), не к разбивкам по сезонам/турнирам.
"""

from sqlalchemy import CheckConstraint, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import TimestampMixin


class ArchivePlayerStat(TimestampMixin, Base):
    __tablename__ = "player_stats_adjustment"

    # Одна поправка на игрока: player_id — первичный ключ
    player_id: Mapped[int] = mapped_column(
        ForeignKey("player.id", ondelete="CASCADE"), primary_key=True
    )
    games: Mapped[int] = mapped_column(default=0, server_default="0")
    goals: Mapped[int] = mapped_column(default=0, server_default="0")
    assists: Mapped[int] = mapped_column(default=0, server_default="0")
    yellow_cards: Mapped[int] = mapped_column(default=0, server_default="0")
    red_cards: Mapped[int] = mapped_column(default=0, server_default="0")
    conceded: Mapped[int] = mapped_column(default=0, server_default="0")

    __table_args__ = (
        CheckConstraint(
            "games >= 0 AND goals >= 0 AND assists >= 0 AND yellow_cards >= 0"
            " AND red_cards >= 0 AND conceded >= 0",
            name="non_negative",
        ),
    )
