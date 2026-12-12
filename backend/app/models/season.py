from datetime import date

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint, false, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import EXTERNAL_ID_LENGTH, TimestampMixin, str_enum
from app.models.enums import SeasonHalf


class Season(TimestampMixin, Base):
    __tablename__ = "season"

    id: Mapped[int] = mapped_column(primary_key=True)
    year: Mapped[int]
    half: Mapped[SeasonHalf] = mapped_column(str_enum(SeasonHalf, "half"))
    name: Mapped[str] = mapped_column(String(100))
    start_date: Mapped[date]
    end_date: Mapped[date]
    is_current: Mapped[bool] = mapped_column(default=False, server_default=false())
    external_id: Mapped[str | None] = mapped_column(String(EXTERNAL_ID_LENGTH), unique=True)

    __table_args__ = (
        UniqueConstraint("year", "half"),
        CheckConstraint("end_date > start_date", name="dates_order"),
        # Текущим может быть только один сезон
        Index(
            "uq_season_single_current",
            "is_current",
            unique=True,
            postgresql_where=text("is_current"),
        ),
    )


class TransferWindow(TimestampMixin, Base):
    __tablename__ = "transfer_window"

    id: Mapped[int] = mapped_column(primary_key=True)
    season_id: Mapped[int] = mapped_column(ForeignKey("season.id", ondelete="CASCADE"), index=True)
    starts_on: Mapped[date]
    ends_on: Mapped[date]

    __table_args__ = (CheckConstraint("ends_on >= starts_on", name="dates_order"),)
