"""Заявки на игроков: подача, отмена, поиск дублей (ТЗ, разделы 6.1–6.3, 6.8)."""

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.models import Player, SquadApplication
from app.models.enums import (
    UNRESOLVED_APPLICATION_STATUSES,
    ApplicationStatus,
    ApplicationType,
)
from app.services.audit import log_action
from app.services.legionnaires import ensure_can_apply_for_legionnaire
from app.services.seasons import ensure_transfer_window_open, get_current_season
from app.services.squads import (
    get_active_membership,
    get_player,
    has_unresolved_application,
    lock_team,
)


async def get_application(session: AsyncSession, application_id: int) -> SquadApplication:
    application = await session.get(SquadApplication, application_id)
    if application is None:
        raise NotFoundError("Заявка не найдена", code="APPLICATION_NOT_FOUND")
    return application


async def find_duplicate_players(
    session: AsyncSession,
    last_name: str,
    first_name: str,
    birth_date: date | None,
    middle_name: str | None = None,
) -> list[Player]:
    """Игроки с теми же ФИО и датой рождения (без учёта регистра). Нужны и при подаче
    заявки `new_player`, и админу при подтверждении (ТЗ, 6.2)."""
    query = select(Player).where(
        func.lower(Player.last_name) == last_name.strip().lower(),
        func.lower(Player.first_name) == first_name.strip().lower(),
    )
    query = query.where(
        Player.birth_date.is_(None) if birth_date is None else Player.birth_date == birth_date
    )
    if middle_name:
        query = query.where(
            (Player.middle_name.is_(None))
            | (func.lower(Player.middle_name) == middle_name.strip().lower())
        )
    return list(await session.scalars(query.order_by(Player.id)))


async def _submit_new_player(
    session: AsyncSession,
    team_id: int,
    *,
    last_name: str,
    first_name: str,
    middle_name: str | None,
    birth_date: date | None,
    photo_url: str | None,
    is_legionnaire: bool,
) -> dict:
    for duplicate in await find_duplicate_players(
        session, last_name, first_name, birth_date, middle_name
    ):
        if await get_active_membership(session, duplicate.id) is None:
            raise ConflictError(
                "PLAYER_NOT_FREE_AGENT",
                "Такой игрок уже есть в базе и сейчас свободен: подайте заявку на возвращение",
            )
        raise ConflictError(
            "PLAYER_ALREADY_IN_TEAM",
            "Такой игрок уже есть в базе и состоит в команде: подайте заявку на переход",
        )
    if is_legionnaire:
        await ensure_can_apply_for_legionnaire(session, team_id)
    return {
        "new_last_name": last_name.strip(),
        "new_first_name": first_name.strip(),
        "new_middle_name": middle_name.strip() if middle_name else None,
        "new_birth_date": birth_date,
        "new_photo_url": photo_url,
        "new_is_legionnaire": is_legionnaire,
    }


async def _submit_for_existing_player(
    session: AsyncSession, application_type: ApplicationType, team_id: int, player_id: int
) -> dict:
    player = await get_player(session, player_id)
    if await has_unresolved_application(session, player_id):
        raise ConflictError(
            "PLAYER_HAS_PENDING_APPLICATION", "По игроку уже есть заявка на рассмотрении"
        )
    membership = await get_active_membership(session, player_id)
    data: dict = {"player_id": player_id}
    if application_type == ApplicationType.RETURN:
        if membership is not None:
            raise ConflictError("PLAYER_NOT_FREE_AGENT", "Игрок уже состоит в команде")
    else:
        if membership is None:
            raise ConflictError(
                "PLAYER_IS_FREE_AGENT", "Игрок свободен: подайте заявку на возвращение"
            )
        if membership.team_id == team_id:
            raise ConflictError("SAME_TEAM", "Игрок уже состоит в вашей команде")
        data["from_team_id"] = membership.team_id
    if player.is_legionnaire:
        await ensure_can_apply_for_legionnaire(session, team_id)
    return data


async def submit_application(
    session: AsyncSession,
    *,
    team_id: int,
    application_type: ApplicationType,
    created_by: int | None,
    player_id: int | None = None,
    last_name: str | None = None,
    first_name: str | None = None,
    middle_name: str | None = None,
    birth_date: date | None = None,
    photo_url: str | None = None,
    is_legionnaire: bool = False,
    today: date | None = None,
    check_window: bool = True,
) -> SquadApplication:
    """Подача заявки. `transfer` уходит прежней команде, `new_player` и `return` — админу."""
    season = await get_current_season(session)
    if check_window:
        await ensure_transfer_window_open(session, season, today)
    # Блокировка команды: две одновременные заявки на легионеров не обойдут лимит
    await lock_team(session, team_id)

    if application_type == ApplicationType.NEW_PLAYER:
        if not last_name or not first_name:
            raise AppError("VALIDATION_ERROR", "Укажите фамилию и имя игрока")
        data = await _submit_new_player(
            session,
            team_id,
            last_name=last_name,
            first_name=first_name,
            middle_name=middle_name,
            birth_date=birth_date,
            photo_url=photo_url,
            is_legionnaire=is_legionnaire,
        )
        status = ApplicationStatus.PENDING
    else:
        if player_id is None:
            raise AppError("VALIDATION_ERROR", "Укажите игрока")
        data = await _submit_for_existing_player(session, application_type, team_id, player_id)
        status = (
            ApplicationStatus.AWAITING_CONSENT
            if application_type == ApplicationType.TRANSFER
            else ApplicationStatus.PENDING
        )

    application = SquadApplication(
        type=application_type,
        season_id=season.id,
        team_id=team_id,
        status=status,
        created_by=created_by,
        **data,
    )
    session.add(application)
    await session.flush()
    await log_action(
        session,
        created_by,
        "application.submit",
        "squad_application",
        application.id,
        {
            "type": application_type.value,
            "team_id": team_id,
            "player_id": application.player_id,
            "from_team_id": application.from_team_id,
        },
    )
    return application


def _ensure_unresolved(application: SquadApplication, allowed: tuple[ApplicationStatus, ...]) -> None:
    if application.status not in allowed:
        raise ConflictError(
            "APPLICATION_ALREADY_DECIDED", "По заявке уже принято решение или она не в этом статусе"
        )


async def cancel_application(
    session: AsyncSession,
    application_id: int,
    *,
    actor_id: int | None,
    team_id: int | None = None,
) -> SquadApplication:
    """Отмена подавшей командой, пока нет решения. `team_id` — команда аккаунта (для админа None)."""
    application = await get_application(session, application_id)
    if team_id is not None and application.team_id != team_id:
        raise PermissionDeniedError("Это не заявка вашей команды")
    _ensure_unresolved(application, UNRESOLVED_APPLICATION_STATUSES)
    application.status = ApplicationStatus.CANCELLED
    await session.flush()
    await log_action(session, actor_id, "application.cancel", "squad_application", application.id)
    return application
