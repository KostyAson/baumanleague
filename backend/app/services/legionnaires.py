"""Лимит легионеров: в команде не больше одного (ТЗ, раздел 6.8)."""

from dataclasses import dataclass

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import Player, SquadApplication, SquadMembership
from app.models.enums import UNRESOLVED_APPLICATION_STATUSES

MAX_LEGIONNAIRES = 1

LEGIONNAIRE_LIMIT_MESSAGE = (
    "В команде уже есть легионер или поданная заявка на легионера. Заявить другого можно, "
    "если легионера исключат или заявку отклонят"
)


@dataclass(frozen=True)
class LegionnaireSlot:
    """Состояние лимита для интерфейса (`GET /captain/team/legionnaire-slot`)."""

    has_legionnaire: bool
    has_pending_application: bool

    @property
    def can_apply(self) -> bool:
        return not (self.has_legionnaire or self.has_pending_application)


async def get_legionnaire_slot(
    session: AsyncSession,
    team_id: int,
    *,
    exclude_player_id: int | None = None,
    exclude_application_id: int | None = None,
) -> LegionnaireSlot:
    """Легионер в текущем составе и нерассмотренные заявки на легионеров.

    `exclude_player_id`: игрок не учитывается в составе (его самого отмечают легионером).
    `exclude_application_id`: заявка не учитывается (она сама проводится).
    """
    roster = (
        select(Player.id)
        .join(SquadMembership, SquadMembership.player_id == Player.id)
        .where(
            SquadMembership.team_id == team_id,
            SquadMembership.left_on.is_(None),
            Player.is_legionnaire,
        )
    )
    if exclude_player_id is not None:
        roster = roster.where(Player.id != exclude_player_id)

    applications = (
        select(SquadApplication.id)
        .outerjoin(Player, Player.id == SquadApplication.player_id)
        .where(
            SquadApplication.team_id == team_id,
            SquadApplication.status.in_(UNRESOLVED_APPLICATION_STATUSES),
            or_(SquadApplication.new_is_legionnaire, Player.is_legionnaire),
        )
    )
    if exclude_application_id is not None:
        applications = applications.where(SquadApplication.id != exclude_application_id)

    return LegionnaireSlot(
        has_legionnaire=await session.scalar(roster.limit(1)) is not None,
        has_pending_application=await session.scalar(applications.limit(1)) is not None,
    )


async def ensure_can_apply_for_legionnaire(session: AsyncSession, team_id: int) -> None:
    """Проверка при подаче заявки на легионера: учитывает состав и нерассмотренные заявки."""
    slot = await get_legionnaire_slot(session, team_id)
    if not slot.can_apply:
        raise AppError("LEGIONNAIRE_LIMIT", LEGIONNAIRE_LIMIT_MESSAGE)


async def ensure_roster_has_room(
    session: AsyncSession,
    team_id: int,
    *,
    exclude_player_id: int | None = None,
) -> None:
    """Проверка по фактическому составу (при проведении заявки и прямых операциях админа).

    Нерассмотренные заявки не учитываются: заявка, которую сейчас проводят, сама их занимает.
    Вызывающий код должен держать блокировку строки команды (`lock_team`).
    """
    slot = await get_legionnaire_slot(session, team_id, exclude_player_id=exclude_player_id)
    if slot.has_legionnaire:
        raise AppError("LEGIONNAIRE_LIMIT", LEGIONNAIRE_LIMIT_MESSAGE)


async def set_legionnaire(
    session: AsyncSession, player_id: int, is_legionnaire: bool, *, actor_id: int | None
) -> Player:
    """Админ отмечает игрока легионером: та же проверка лимита по составу (ТЗ, 6.8)."""
    # Импорт здесь, чтобы не было цикла: squads импортирует legionnaires
    from app.services.audit import log_action
    from app.services.players import get_player
    from app.services.squads import get_active_membership, lock_team

    player = await get_player(session, player_id)
    if is_legionnaire and not player.is_legionnaire:
        membership = await get_active_membership(session, player_id)
        if membership is not None:
            await lock_team(session, membership.team_id)
            await ensure_roster_has_room(
                session, membership.team_id, exclude_player_id=player_id
            )
    if player.is_legionnaire != is_legionnaire:
        player.is_legionnaire = is_legionnaire
        await session.flush()
        await log_action(
            session,
            actor_id,
            "player.set_legionnaire",
            "player",
            player.id,
            {"is_legionnaire": is_legionnaire},
        )
    return player
