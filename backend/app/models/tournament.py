from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    PrimaryKeyConstraint,
    String,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.base import EXTERNAL_ID_LENGTH, TimestampMixin, str_enum
from app.models.enums import TournamentStatus, TournamentType
from app.models.season import Season


class Division(TimestampMixin, Base):
    __tablename__ = "division"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    level: Mapped[int] = mapped_column(unique=True)

    __table_args__ = (CheckConstraint("level >= 1", name="level_positive"),)


class Tournament(TimestampMixin, Base):
    __tablename__ = "tournament"

    id: Mapped[int] = mapped_column(primary_key=True)
    season_id: Mapped[int] = mapped_column(ForeignKey("season.id"), index=True)
    type: Mapped[TournamentType] = mapped_column(str_enum(TournamentType, "type"))
    # Только у лиги
    division_id: Mapped[int | None] = mapped_column(ForeignKey("division.id"))
    name: Mapped[str] = mapped_column(String(200))
    rounds_count: Mapped[int] = mapped_column(default=1, server_default="1")
    status: Mapped[TournamentStatus] = mapped_column(
        str_enum(TournamentStatus, "status"),
        default=TournamentStatus.PLANNED,
        server_default=TournamentStatus.PLANNED.value,
    )
    winner_team_id: Mapped[int | None] = mapped_column(ForeignKey("team.id", ondelete="SET NULL"))
    external_id: Mapped[str | None] = mapped_column(String(EXTERNAL_ID_LENGTH), unique=True)

    season: Mapped[Season] = relationship(lazy="raise")
    division: Mapped[Division | None] = relationship(lazy="raise")

    __table_args__ = (
        # Одна лига на дивизион в сезоне (для кубков division_id = NULL, NULL-ы не конфликтуют)
        UniqueConstraint("season_id", "division_id"),
        # Один кубок и один суперкубок на сезон
        Index(
            "uq_tournament_one_cup_per_season",
            "season_id",
            unique=True,
            postgresql_where=text("type = 'cup'"),
        ),
        Index(
            "uq_tournament_one_supercup_per_season",
            "season_id",
            unique=True,
            postgresql_where=text("type = 'supercup'"),
        ),
        CheckConstraint("(type = 'league') = (division_id IS NOT NULL)", name="league_has_division"),
        CheckConstraint("rounds_count >= 1", name="rounds_positive"),
    )


class TournamentTeam(TimestampMixin, Base):
    __tablename__ = "tournament_team"

    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournament.id", ondelete="CASCADE"))
    team_id: Mapped[int] = mapped_column(ForeignKey("team.id"), index=True)
    # Номер посева в кубке
    seed: Mapped[int | None]
    # Проходит первый раунд кубка без игры
    has_bye: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Ручное решение админа при равенстве всех критериев таблицы (чем меньше, тем выше место)
    tiebreak_override: Mapped[int | None]

    __table_args__ = (PrimaryKeyConstraint("tournament_id", "team_id", name="pk_tournament_team"),)
