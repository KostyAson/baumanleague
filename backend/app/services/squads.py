"""Составы: членство, исключения, прямые операции админа (ТЗ, разделы 6.4, 6.5, 6.8).

Сервисы делают flush, но не commit. Даты ухода и прихода — сегодняшние (`today` можно передать
для тестов и импорта).
"""

from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.models import (
    Match,
    MatchEvent,
    MatchLineup,
    Season,
    SquadApplication,
    SquadMembership,
    Team,
)
from app.models.enums import (
    UNRESOLVED_APPLICATION_STATUSES,
    ApplicationStatus,
    ApplicationType,
    JoinedVia,
    LeftVia,
    MatchStatus,
    ProtocolStatus,
)
from app.services.audit import log_action
from app.services.legionnaires import ensure_roster_has_room
from app.services.players import get_player
from app.services.seasons import get_current_season


async def lock_team(session: AsyncSession, team_id: int) -> Team:
    """Блокирует строку команды (`SELECT ... FOR UPDATE`): проверки лимита идут по очереди."""
    team = await session.scalar(select(Team).where(Team.id == team_id).with_for_update())
    if team is None:
        raise NotFoundError("Команда не найдена", code="TEAM_NOT_FOUND")
    return team


async def get_active_membership(session: AsyncSession, player_id: int) -> SquadMembership | None:
    return await session.scalar(
        select(SquadMembership).where(
            SquadMembership.player_id == player_id, SquadMembership.left_on.is_(None)
        )
    )


async def has_unresolved_application(session: AsyncSession, player_id: int) -> bool:
    found = await session.scalar(
        select(SquadApplication.id)
        .where(
            SquadApplication.player_id == player_id,
            SquadApplication.status.in_(UNRESOLVED_APPLICATION_STATUSES),
        )
        .limit(1)
    )
    return found is not None


async def open_membership(
    session: AsyncSession,
    *,
    player_id: int,
    team_id: int,
    season_id: int,
    joined_on: date,
    joined_via: JoinedVia,
    previous_membership_id: int | None = None,
    application_id: int | None = None,
    shirt_number: int | None = None,
) -> SquadMembership:
    membership = SquadMembership(
        player_id=player_id,
        team_id=team_id,
        season_id=season_id,
        joined_on=joined_on,
        joined_via=joined_via,
        previous_membership_id=previous_membership_id,
        application_id=application_id,
        shirt_number=shirt_number,
    )
    session.add(membership)
    await session.flush()
    return membership


def close_membership(membership: SquadMembership, left_on: date, left_via: LeftVia) -> None:
    membership.left_on = max(left_on, membership.joined_on)
    membership.left_via = left_via


async def _clear_future_lineups(session: AsyncSession, player_id: int, team_id: int) -> int:
    """Убирает игрока из незакрытых составов команды на будущие матчи (ТЗ, 6.4).

    Заодно из этих матчей удаляются события игрока и его ассистентство: событие игрока
    вне состава закрыть протоколом нельзя, а ассистент должен быть из состава своей команды.
    """
    open_matches = select(Match.id).where(
        Match.protocol_status == ProtocolStatus.OPEN,
        Match.status.in_((MatchStatus.SCHEDULED, MatchStatus.POSTPONED)),
        (Match.home_team_id == team_id) | (Match.away_team_id == team_id),
    )
    result = await session.execute(
        delete(MatchLineup).where(
            MatchLineup.player_id == player_id,
            MatchLineup.team_id == team_id,
            MatchLineup.match_id.in_(open_matches),
        )
    )
    await session.execute(
        delete(MatchEvent).where(
            MatchEvent.match_id.in_(open_matches),
            (MatchEvent.player_id == player_id)
            | (MatchEvent.assist_player_id == player_id),
        )
    )
    return result.rowcount or 0


def _convert_awaiting_transfers_to_return(
    applications: list[SquadApplication],
) -> None:
    """Исключённый игрок больше не в прежней команде: transfer становится return/pending (ТЗ, 6.3)."""
    for application in applications:
        application.type = ApplicationType.RETURN
        application.status = ApplicationStatus.PENDING
        application.from_team_id = None


async def release_player(
    session: AsyncSession,
    player_id: int,
    *,
    actor_id: int | None,
    team_id: int | None = None,
    today: date | None = None,
) -> SquadMembership:
    """Исключение из состава без подтверждения и без ограничения по трансферному окну (ТЗ, 6.4).

    `team_id` задаётся для аккаунта команды: исключить можно только игрока своего состава.
    Отметка «капитан» при исключении не снимается (ТЗ, 4.2).
    """
    today = today or date.today()
    membership = await get_active_membership(session, player_id)
    if membership is None or (team_id is not None and membership.team_id != team_id):
        raise NotFoundError("Игрок не состоит в команде", code="PLAYER_NOT_IN_TEAM")
    await lock_team(session, membership.team_id)

    close_membership(membership, today, LeftVia.RELEASE)
    cleared = await _clear_future_lineups(session, player_id, membership.team_id)

    waiting = list(
        await session.scalars(
            select(SquadApplication).where(
                SquadApplication.player_id == player_id,
                SquadApplication.type == ApplicationType.TRANSFER,
                SquadApplication.from_team_id == membership.team_id,
                SquadApplication.status.in_(
                    (ApplicationStatus.AWAITING_CONSENT, ApplicationStatus.CONSENT_DECLINED)
                ),
            )
        )
    )
    _convert_awaiting_transfers_to_return(waiting)
    await session.flush()

    await log_action(
        session,
        actor_id,
        "squad.release",
        "squad_membership",
        membership.id,
        {
            "player_id": player_id,
            "team_id": membership.team_id,
            "left_on": today.isoformat(),
            "lineups_cleared": cleared,
            "applications_converted": [a.id for a in waiting],
        },
    )
    return membership


async def undo_release(
    session: AsyncSession, player_id: int, *, actor_id: int | None
) -> SquadMembership:
    """Отмена исключения (только админ): членство восстанавливается, если игрок ещё свободен.

    Если исключение было в прошлом сезоне, а текущий сезон уже открыт, закрытое членство
    прошлого сезона не переоткрывается (тогда бы появилось активное членство «чужого» сезона).
    Вместо этого в текущем сезоне открывается новое членство той же команды со способом прихода
    `return` (ТЗ, 6.4, 6.7). История сохраняет и исключение, и возвращение.
    """
    player = await get_player(session, player_id)
    if await get_active_membership(session, player_id) is not None:
        raise ConflictError("PLAYER_NOT_FREE_AGENT", "Игрок уже состоит в команде")
    last = await session.scalar(
        select(SquadMembership)
        .where(SquadMembership.player_id == player_id)
        .order_by(SquadMembership.joined_on.desc(), SquadMembership.id.desc())
        .limit(1)
    )
    if last is None or last.left_via != LeftVia.RELEASE:
        raise ConflictError("NOTHING_TO_UNDO", "Последним событием игрока не было исключения")
    await lock_team(session, last.team_id)
    if player.is_legionnaire:
        await ensure_roster_has_room(session, last.team_id)

    current = await session.scalar(select(Season).where(Season.is_current))
    if current is not None and last.season_id != current.id:
        # Исключение в прошлом сезоне: старое членство остаётся закрытым, открываем новое.
        membership = await open_membership(
            session,
            player_id=player_id,
            team_id=last.team_id,
            season_id=current.id,
            joined_on=current.start_date,
            joined_via=JoinedVia.RETURN,
            previous_membership_id=last.id,
        )
        await log_action(
            session,
            actor_id,
            "squad.undo_release",
            "squad_membership",
            membership.id,
            {
                "player_id": player_id,
                "team_id": last.team_id,
                "reopened_in_season_id": current.id,
            },
        )
        return membership

    last.left_on = None
    last.left_via = None
    await session.flush()
    await log_action(
        session,
        actor_id,
        "squad.undo_release",
        "squad_membership",
        last.id,
        {"player_id": player_id, "team_id": last.team_id},
    )
    return last


async def add_player_to_team(
    session: AsyncSession,
    player_id: int,
    team_id: int,
    *,
    actor_id: int | None,
    shirt_number: int | None = None,
    joined_via: JoinedVia = JoinedVia.ADMIN,
    application_id: int | None = None,
    today: date | None = None,
) -> SquadMembership:
    """Включает свободного агента в команду. Лимит легионеров проверяется по фактическому составу."""
    today = today or date.today()
    season = await get_current_season(session)
    await lock_team(session, team_id)
    player = await get_player(session, player_id)
    if await get_active_membership(session, player_id) is not None:
        raise ConflictError("PLAYER_NOT_FREE_AGENT", "Игрок уже состоит в команде")
    if player.is_legionnaire:
        await ensure_roster_has_room(session, team_id)

    membership = await open_membership(
        session,
        player_id=player_id,
        team_id=team_id,
        season_id=season.id,
        joined_on=today,
        joined_via=joined_via,
        application_id=application_id,
        shirt_number=shirt_number,
    )
    await log_action(
        session,
        actor_id,
        "squad.add",
        "squad_membership",
        membership.id,
        {"player_id": player_id, "team_id": team_id, "joined_via": joined_via.value},
    )
    return membership


async def transfer_player(
    session: AsyncSession,
    player_id: int,
    to_team_id: int,
    *,
    actor_id: int | None,
    shirt_number: int | None = None,
    application_id: int | None = None,
    joined_via: JoinedVia = JoinedVia.TRANSFER,
    left_via: LeftVia = LeftVia.TRANSFER,
    today: date | None = None,
) -> SquadMembership:
    """Перевод из команды в команду без статуса свободного агента (ТЗ, 6.5).

    У текущего членства проставляется дата и способ ухода, создаётся новое со ссылкой на прежнее.
    """
    today = today or date.today()
    season = await get_current_season(session)
    await lock_team(session, to_team_id)
    player = await get_player(session, player_id)
    current = await get_active_membership(session, player_id)
    if current is None:
        raise ConflictError("PLAYER_IS_FREE_AGENT", "Игрок не состоит ни в какой команде")
    if current.team_id == to_team_id:
        raise ConflictError("SAME_TEAM", "Игрок уже состоит в этой команде")
    if player.is_legionnaire:
        await ensure_roster_has_room(session, to_team_id)

    from_team_id = current.team_id
    close_membership(current, today, left_via)
    cleared = await _clear_future_lineups(session, player_id, from_team_id)
    await session.flush()
    membership = await open_membership(
        session,
        player_id=player_id,
        team_id=to_team_id,
        season_id=season.id,
        joined_on=today,
        joined_via=joined_via,
        previous_membership_id=current.id,
        application_id=application_id,
        shirt_number=shirt_number,
    )
    await log_action(
        session,
        actor_id,
        "squad.transfer",
        "squad_membership",
        membership.id,
        {
            "player_id": player_id,
            "from_team_id": from_team_id,
            "to_team_id": to_team_id,
            "lineups_cleared": cleared,
        },
    )
    return membership
