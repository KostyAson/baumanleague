"""Решения по заявкам и их проведение (ТЗ, разделы 6.3, 6.5).

Проведение заявки выполняется в транзакции вызывающего кода: статус, членство и аудит
фиксируются вместе. Лимит легионеров повторно проверяется по фактическому составу
с блокировкой строки команды (раздел 6.8).
"""

from datetime import UTC, date, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, PermissionDeniedError
from app.models import SquadApplication
from app.models.enums import ApplicationStatus, ApplicationType, JoinedVia, LeftVia
from app.services.applications import get_application
from app.services.audit import log_action
from app.services.players import create_player
from app.services.squads import (
    add_player_to_team,
    get_active_membership,
    lock_team,
    transfer_player,
)

# Из каких статусов заявку решает админ
ADMIN_DECIDABLE: dict[ApplicationType, tuple[ApplicationStatus, ...]] = {
    ApplicationType.NEW_PLAYER: (ApplicationStatus.PENDING,),
    ApplicationType.RETURN: (ApplicationStatus.PENDING,),
    ApplicationType.TRANSFER: (
        ApplicationStatus.AWAITING_CONSENT,
        ApplicationStatus.CONSENT_DECLINED,
    ),
}


def _already_decided() -> ConflictError:
    return ConflictError(
        "APPLICATION_ALREADY_DECIDED", "По заявке уже принято решение или она не в этом статусе"
    )


def _ensure_admin_can_decide(application: SquadApplication) -> None:
    if application.status not in ADMIN_DECIDABLE[application.type]:
        raise _already_decided()


async def _execute(
    session: AsyncSession, application: SquadApplication, actor_id: int | None, today: date
) -> None:
    """Проведение заявки: создаёт или переводит членство (ТЗ, 6.5)."""
    await lock_team(session, application.team_id)

    if application.type == ApplicationType.NEW_PLAYER:
        created = await create_player(
            session,
            last_name=application.new_last_name or "",
            first_name=application.new_first_name or "",
            middle_name=application.new_middle_name,
            birth_date=application.new_birth_date,
            photo_url=application.new_photo_url,
            is_legionnaire=application.new_is_legionnaire,
            actor_id=actor_id,
        )
        player = created.player
        application.player_id = player.id
        await add_player_to_team(
            session,
            player.id,
            application.team_id,
            actor_id=actor_id,
            joined_via=JoinedVia.NEW_PLAYER,
            application_id=application.id,
            today=today,
        )
    elif application.type == ApplicationType.RETURN:
        assert application.player_id is not None
        # Прежняя команда игрока не учитывается; игрок обязан быть свободным
        await add_player_to_team(
            session,
            application.player_id,
            application.team_id,
            actor_id=actor_id,
            joined_via=JoinedVia.RETURN,
            application_id=application.id,
            today=today,
        )
    else:
        assert application.player_id is not None
        current = await get_active_membership(session, application.player_id)
        if current is None or current.team_id != application.from_team_id:
            raise ConflictError(
                "PLAYER_NOT_IN_SOURCE_TEAM", "Игрок больше не состоит в прежней команде"
            )
        await transfer_player(
            session,
            application.player_id,
            application.team_id,
            actor_id=actor_id,
            application_id=application.id,
            joined_via=JoinedVia.TRANSFER,
            left_via=LeftVia.TRANSFER,
            today=today,
        )


async def approve_application(
    session: AsyncSession,
    application_id: int,
    *,
    actor_id: int | None,
    today: date | None = None,
) -> SquadApplication:
    """Подтверждение админом. Для `transfer` возможно и вопреки отказу (`consent_declined`)."""
    application = await get_application(session, application_id)
    _ensure_admin_can_decide(application)
    await _execute(session, application, actor_id, today or date.today())
    application.status = ApplicationStatus.APPROVED
    application.reviewed_by = actor_id
    application.reviewed_at = datetime.now(UTC)
    await session.flush()
    await log_action(
        session,
        actor_id,
        "application.approve",
        "squad_application",
        application.id,
        {"type": application.type.value, "player_id": application.player_id},
    )
    return application


async def reject_application(
    session: AsyncSession,
    application_id: int,
    *,
    actor_id: int | None,
    reason: str | None = None,
) -> SquadApplication:
    application = await get_application(session, application_id)
    _ensure_admin_can_decide(application)
    application.status = ApplicationStatus.REJECTED
    application.reviewed_by = actor_id
    application.reviewed_at = datetime.now(UTC)
    application.reject_reason = reason
    await session.flush()
    await log_action(
        session, actor_id, "application.reject", "squad_application", application.id,
        {"reason": reason},
    )
    return application


def _ensure_source_team(application: SquadApplication, team_id: int) -> None:
    if application.type != ApplicationType.TRANSFER:
        raise AppError("NOT_A_TRANSFER", "Согласие запрашивается только по заявкам на переход")
    if application.from_team_id != team_id:
        raise PermissionDeniedError("Это не запрос к вашей команде", code="NOT_SOURCE_TEAM")


async def consent_transfer(
    session: AsyncSession,
    application_id: int,
    *,
    team_id: int,
    actor_id: int | None,
    today: date | None = None,
) -> SquadApplication:
    """Согласие прежней команды. Сразу проводит переход: решение админа не нужно.

    Действует и после закрытия трансферного окна, если заявка была подана в окно.
    """
    application = await get_application(session, application_id)
    _ensure_source_team(application, team_id)
    if application.status != ApplicationStatus.AWAITING_CONSENT:
        raise _already_decided()
    now = datetime.now(UTC)
    await _execute(session, application, actor_id, today or date.today())
    application.status = ApplicationStatus.APPROVED
    application.consent_by = actor_id
    application.consent_at = now
    application.reviewed_by = actor_id
    application.reviewed_at = now
    await session.flush()
    await log_action(
        session,
        actor_id,
        "application.consent",
        "squad_application",
        application.id,
        {"player_id": application.player_id, "from_team_id": team_id},
    )
    return application


async def decline_transfer(
    session: AsyncSession,
    application_id: int,
    *,
    team_id: int,
    actor_id: int | None,
    comment: str | None = None,
) -> SquadApplication:
    """Отказ прежней команды: заявка переходит к админу (`consent_declined`)."""
    application = await get_application(session, application_id)
    _ensure_source_team(application, team_id)
    if application.status != ApplicationStatus.AWAITING_CONSENT:
        raise _already_decided()
    application.status = ApplicationStatus.CONSENT_DECLINED
    application.consent_by = actor_id
    application.consent_at = datetime.now(UTC)
    application.consent_comment = comment
    await session.flush()
    await log_action(
        session,
        actor_id,
        "application.decline",
        "squad_application",
        application.id,
        {"comment": comment},
    )
    return application
