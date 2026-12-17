from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    PrimaryKeyConstraint,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import EXTERNAL_ID_LENGTH, TimestampMixin, str_enum
from app.models.enums import EventType, MatchStatus, ProtocolStatus, TechnicalResult


class Match(TimestampMixin, Base):
    __tablename__ = "match"

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournament.id"), index=True)
    # Тур лиги или раунд кубка (1 — первый раунд)
    round: Mapped[int]
    # Слот в сетке кубка; победитель слота s идёт в слот ceil(s/2) следующего раунда
    bracket_slot: Mapped[int | None]
    # Команды могут быть неизвестны, пока не сыгран предыдущий раунд кубка
    home_team_id: Mapped[int | None] = mapped_column(ForeignKey("team.id"), index=True)
    away_team_id: Mapped[int | None] = mapped_column(ForeignKey("team.id"), index=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    venue_id: Mapped[int | None] = mapped_column(ForeignKey("venue.id", ondelete="SET NULL"))
    status: Mapped[MatchStatus] = mapped_column(
        str_enum(MatchStatus, "status"),
        default=MatchStatus.SCHEDULED,
        server_default=MatchStatus.SCHEDULED.value,
    )
    home_score: Mapped[int | None]
    away_score: Mapped[int | None]
    # Серия пенальти (кубок и суперкубок)
    home_penalties: Mapped[int | None]
    away_penalties: Mapped[int | None]
    technical_result: Mapped[TechnicalResult | None] = mapped_column(
        str_enum(TechnicalResult, "technical_result")
    )
    mvp_player_id: Mapped[int | None] = mapped_column(ForeignKey("player.id", ondelete="SET NULL"))
    # Судья без аккаунта: для архивных матчей (ТЗ, раздел 14, вопрос 5)
    referee_name: Mapped[str | None] = mapped_column(String(200))
    protocol_status: Mapped[ProtocolStatus] = mapped_column(
        str_enum(ProtocolStatus, "protocol_status"),
        default=ProtocolStatus.OPEN,
        server_default=ProtocolStatus.OPEN.value,
    )
    external_id: Mapped[str | None] = mapped_column(String(EXTERNAL_ID_LENGTH), unique=True)

    __table_args__ = (
        CheckConstraint("home_team_id <> away_team_id", name="different_teams"),
        CheckConstraint(
            "(home_score IS NULL OR home_score >= 0) AND (away_score IS NULL OR away_score >= 0)"
            " AND (home_penalties IS NULL OR home_penalties >= 0)"
            " AND (away_penalties IS NULL OR away_penalties >= 0)",
            name="scores_non_negative",
        ),
        Index(
            "uq_match_bracket_slot",
            "tournament_id",
            "round",
            "bracket_slot",
            unique=True,
            postgresql_where=text("bracket_slot IS NOT NULL"),
        ),
        # Быстрый поиск матчей турнира по турам (расписание лиги)
        Index("ix_match_tournament_round", "tournament_id", "round"),
    )


class MatchReferee(TimestampMixin, Base):
    __tablename__ = "match_referee"

    match_id: Mapped[int] = mapped_column(ForeignKey("match.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)

    __table_args__ = (PrimaryKeyConstraint("match_id", "user_id", name="pk_match_referee"),)


class MatchLineup(TimestampMixin, Base):
    """Состав на матч. Игрок может быть в составе матча только один раз."""

    __tablename__ = "match_lineup"

    match_id: Mapped[int] = mapped_column(ForeignKey("match.id", ondelete="CASCADE"))
    player_id: Mapped[int] = mapped_column(ForeignKey("player.id"), index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("team.id"))
    shirt_number: Mapped[int | None]
    is_goalkeeper: Mapped[bool] = mapped_column(default=False, server_default=text("false"))

    __table_args__ = (
        PrimaryKeyConstraint("match_id", "player_id", name="pk_match_lineup"),
        # Номер на футболке в составе: тот же диапазон, что у squad_membership.shirt_number (4.6)
        CheckConstraint(
            "shirt_number IS NULL OR shirt_number BETWEEN 0 AND 999",
            name="shirt_number_range",
        ),
        # Один вратарь на команду в матче
        Index(
            "uq_match_lineup_one_goalkeeper",
            "match_id",
            "team_id",
            unique=True,
            postgresql_where=text("is_goalkeeper"),
        ),
        # Составы команды: поиск по команде и матчу
        Index("ix_match_lineup_team_match", "team_id", "match_id"),
    )


class MatchEvent(TimestampMixin, Base):
    __tablename__ = "match_event"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("match.id", ondelete="CASCADE"), index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("team.id"))
    type: Mapped[EventType] = mapped_column(str_enum(EventType, "type"))
    player_id: Mapped[int] = mapped_column(ForeignKey("player.id"), index=True)
    assist_player_id: Mapped[int | None] = mapped_column(ForeignKey("player.id"), index=True)
    minute: Mapped[int | None]

    __table_args__ = (
        # Минута — от 1 и выше: в архивных данных старого сайта встречаются «минуты» 500+
        CheckConstraint("minute IS NULL OR minute >= 1", name="minute_range"),
        CheckConstraint(
            "assist_player_id IS NULL OR type IN ('goal', 'penalty_goal')",
            name="assist_only_for_goals",
        ),
        CheckConstraint(
            "assist_player_id IS NULL OR assist_player_id <> player_id", name="assist_not_scorer"
        ),
    )


class MatchShootout(TimestampMixin, Base):
    """Серия послематчевых пенальти поигроково (кто бил и забил ли).

    Агрегат серии хранится в `match.home_penalties` / `match.away_penalties`; эта таблица
    расшифровывает серию по ударам. В статистику серии не входят (ТЗ, раздел 7).
    """

    __tablename__ = "match_shootout"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("match.id", ondelete="CASCADE"), index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("team.id"))
    player_id: Mapped[int] = mapped_column(ForeignKey("player.id"), index=True)
    # Порядок удара в серии (1 — первый удар)
    order: Mapped[int]
    scored: Mapped[bool] = mapped_column(default=False, server_default=text("false"))

    __table_args__ = (
        # Один игрок бьёт один удар в серии матча
        UniqueConstraint("match_id", "player_id", name="uq_match_shootout_match_player"),
    )
