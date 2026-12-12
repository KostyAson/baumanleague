from datetime import date

from sqlalchemy import CheckConstraint, ForeignKey, Index, text
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import TimestampMixin, str_enum
from app.models.enums import JoinedVia, LeftVia


class SquadMembership(TimestampMixin, Base):
    """Членство игрока в команде в рамках сезона.

    Период [joined_on, left_on) — полуинтервал: уход и приход в один день (переход)
    не считаются пересечением. Пустой left_on — членство продолжается.
    """

    __tablename__ = "squad_membership"

    id: Mapped[int] = mapped_column(primary_key=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("player.id"), index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("team.id"), index=True)
    season_id: Mapped[int] = mapped_column(ForeignKey("season.id"), index=True)
    joined_on: Mapped[date]
    left_on: Mapped[date | None]
    joined_via: Mapped[JoinedVia] = mapped_column(str_enum(JoinedVia, "joined_via"))
    left_via: Mapped[LeftVia | None] = mapped_column(str_enum(LeftVia, "left_via"))
    previous_membership_id: Mapped[int | None] = mapped_column(
        ForeignKey("squad_membership.id", ondelete="SET NULL")
    )
    application_id: Mapped[int | None] = mapped_column(
        ForeignKey("squad_application.id", ondelete="SET NULL")
    )
    shirt_number: Mapped[int | None]

    __table_args__ = (
        # Игрок в каждый момент состоит не больше чем в одной команде (ТЗ, 6.2, 9)
        ExcludeConstraint(
            ("player_id", "="),
            (text("daterange(joined_on, left_on, '[)')"), "&&"),
            using="gist",
            name="ex_squad_membership_player_period",
        ),
        CheckConstraint("left_on IS NULL OR left_on >= joined_on", name="period_order"),
        CheckConstraint("(left_on IS NULL) = (left_via IS NULL)", name="left_fields_together"),
        CheckConstraint(
            "shirt_number IS NULL OR shirt_number BETWEEN 0 AND 999", name="shirt_number_range"
        ),
        # Состав команды: быстрый поиск активных членств
        Index("ix_squad_membership_team_season_active", "team_id", "season_id", "left_on"),
    )
