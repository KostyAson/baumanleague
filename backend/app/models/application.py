from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, false, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import TimestampMixin, str_enum
from app.models.enums import ApplicationStatus, ApplicationType


class SquadApplication(TimestampMixin, Base):
    __tablename__ = "squad_application"

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[ApplicationType] = mapped_column(str_enum(ApplicationType, "type"))
    season_id: Mapped[int] = mapped_column(ForeignKey("season.id"), index=True)
    # Команда, подавшая заявку (в которую игрок вступает)
    team_id: Mapped[int] = mapped_column(ForeignKey("team.id"), index=True)
    # Для new_player заполняется при проведении заявки
    player_id: Mapped[int | None] = mapped_column(ForeignKey("player.id"), index=True)
    # Только для transfer: прежняя команда
    from_team_id: Mapped[int | None] = mapped_column(ForeignKey("team.id"), index=True)

    # Данные нового игрока (только для new_player)
    new_last_name: Mapped[str | None] = mapped_column(String(100))
    new_first_name: Mapped[str | None] = mapped_column(String(100))
    new_middle_name: Mapped[str | None] = mapped_column(String(100))
    new_birth_date: Mapped[date | None]
    new_photo_url: Mapped[str | None] = mapped_column(String(500))
    new_is_legionnaire: Mapped[bool] = mapped_column(default=False, server_default=false())

    status: Mapped[ApplicationStatus] = mapped_column(str_enum(ApplicationStatus, "status"))
    consent_by: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consent_comment: Mapped[str | None] = mapped_column(String(500))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reject_reason: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (
        # Одна нерассмотренная заявка на игрока
        Index(
            "uq_squad_application_one_unresolved_per_player",
            "player_id",
            unique=True,
            postgresql_where=text("status IN ('awaiting_consent', 'consent_declined', 'pending')"),
        ),
        # Одна нерассмотренная заявка new_player на человека (ФИО и дата рождения, без учёта регистра)
        Index(
            "uq_squad_application_new_player_pending",
            text("lower(new_last_name)"),
            text("lower(new_first_name)"),
            text("coalesce(new_birth_date, '1900-01-01'::date)"),
            unique=True,
            postgresql_where=text("type = 'new_player' AND status = 'pending'"),
        ),
        CheckConstraint(
            "type <> 'transfer' OR (player_id IS NOT NULL AND from_team_id IS NOT NULL)",
            name="transfer_fields",
        ),
        CheckConstraint("type <> 'return' OR player_id IS NOT NULL", name="return_fields"),
        CheckConstraint(
            "type <> 'new_player' OR (new_last_name IS NOT NULL AND new_first_name IS NOT NULL)",
            name="new_player_fields",
        ),
        CheckConstraint("from_team_id IS NULL OR from_team_id <> team_id", name="different_teams"),
        # Статусы awaiting_consent и consent_declined бывают только у transfer
        CheckConstraint(
            "type = 'transfer' OR status NOT IN ('awaiting_consent', 'consent_declined')",
            name="status_matches_type",
        ),
    )


class ApplicationDocument(TimestampMixin, Base):
    """Документ заявки. Файл лежит в закрытой папке, публичных ссылок нет (ТЗ, 6.9)."""

    __tablename__ = "application_document"

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("squad_application.id", ondelete="CASCADE"), index=True
    )
    file_path: Mapped[str] = mapped_column(String(500))
    original_name: Mapped[str] = mapped_column(String(300))
    mime_type: Mapped[str] = mapped_column(String(100))
    size: Mapped[int]
