"""Заявки на игроков: подача, отмена, поиск дублей (ТЗ, разделы 6.1–6.3, 6.8)."""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.errors import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.models import Player, Season, SquadApplication, Team
from app.models.enums import (
    UNRESOLVED_APPLICATION_STATUSES,
    ApplicationStatus,
    ApplicationType,
)
from app.services.audit import log_action
from app.services.legionnaires import ensure_can_apply_for_legionnaire
from app.services.players import find_duplicate_players, get_player
from app.services.seasons import ensure_transfer_window_open, get_current_season
from app.services.squads import (
    get_active_membership,
    has_unresolved_application,
    lock_team,
)


@dataclass(frozen=True)
class ApplicationRow:
    """Заявка с сезоном, командой, прежней командой и игроком (для панели админа, задача 4.6)."""

    application: SquadApplication
    season: Season
    team: Team
    from_team: Team | None
    player: Player | None


def _application_rows_query():
    """Заявки с присоединёнными сезоном, командой, прежней командой и игроком."""
    from_team = aliased(Team)
    return (
        select(SquadApplication, Season, Team, from_team, Player)
        .join(Season, Season.id == SquadApplication.season_id)
        .join(Team, Team.id == SquadApplication.team_id)
        .outerjoin(from_team, from_team.id == SquadApplication.from_team_id)
        .outerjoin(Player, Player.id == SquadApplication.player_id)
    )


async def get_application(session: AsyncSession, application_id: int) -> SquadApplication:
    application = await session.get(SquadApplication, application_id)
    if application is None:
        raise NotFoundError("Заявка не найдена", code="APPLICATION_NOT_FOUND")
    return application


async def get_application_row(session: AsyncSession, application_id: int) -> ApplicationRow:
    """Заявка со связанными сущностями для страницы заявки в панели админа (задача 4.6)."""
    row = (
        await session.execute(
            _application_rows_query().where(SquadApplication.id == application_id)
        )
    ).first()
    if row is None:
        raise NotFoundError("Заявка не найдена", code="APPLICATION_NOT_FOUND")
    return ApplicationRow(*row)


async def list_applications(
    session: AsyncSession,
    *,
    status: ApplicationStatus | None = None,
    application_type: ApplicationType | None = None,
    team_id: int | None = None,
    from_team_id: int | None = None,
    season_id: int | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[ApplicationRow], int]:
    """Список заявок (задачи 4.6, 4.10): фильтры и пагинация, свежие сверху.

    `team_id` — команда, подавшая заявку; `from_team_id` — прежняя команда (входящие переходы
    в панели капитана: `GET /captain/transfer-requests`).
    """
    conditions: list = []
    if status is not None:
        conditions.append(SquadApplication.status == status)
    if application_type is not None:
        conditions.append(SquadApplication.type == application_type)
    if team_id is not None:
        conditions.append(SquadApplication.team_id == team_id)
    if from_team_id is not None:
        conditions.append(SquadApplication.from_team_id == from_team_id)
    if season_id is not None:
        conditions.append(SquadApplication.season_id == season_id)

    rows = await session.execute(
        _application_rows_query()
        .where(*conditions)
        .order_by(SquadApplication.created_at.desc(), SquadApplication.id.desc())
        .limit(limit)
        .offset(offset)
    )
    total = await session.scalar(
        select(func.count()).select_from(SquadApplication).where(*conditions)
    )
    return [ApplicationRow(*row) for row in rows], total or 0


async def _submit_new_player(
    session: AsyncSession,
    team_id: int,
    *,
    last_name: str,
    first_name: str,
    middle_name: str | None,
    birth_date: date | None,
    is_legionnaire: bool,
) -> dict:
    for duplicate in await find_duplicate_players(
        session, last_name, first_name, birth_date, middle_name
    ):
        if await get_active_membership(session, duplicate.id) is None:
            raise ConflictError(
                "PLAYER_DUPLICATE_FREE_AGENT",
                "Такой игрок уже есть в базе и сейчас свободен: подайте заявку на возвращение",
            )
        raise ConflictError(
            "PLAYER_ALREADY_IN_TEAM",
            "Такой игрок уже есть в базе и состоит в команде: подайте заявку на переход",
        )
    if await _has_pending_new_player(session, last_name, first_name, birth_date):
        raise ConflictError(
            "PLAYER_HAS_PENDING_APPLICATION",
            "По такому игроку уже есть нерассмотренная заявка на добавление",
        )
    if is_legionnaire:
        await ensure_can_apply_for_legionnaire(session, team_id)
    return {
        "new_last_name": last_name.strip(),
        "new_first_name": first_name.strip(),
        "new_middle_name": middle_name.strip() if middle_name else None,
        "new_birth_date": birth_date,
        "new_is_legionnaire": is_legionnaire,
    }


async def _has_pending_new_player(
    session: AsyncSession, last_name: str, first_name: str, birth_date: date | None
) -> bool:
    """Есть ли нерассмотренная заявка `new_player` на того же человека (ФИО и дата рождения).

    Сравнение без учёта регистра; заявки без даты рождения сравниваются как `1900-01-01` —
    так же, как строится частичный уникальный индекс `uq_squad_application_new_player_pending`.
    """
    normalized_birth = func.coalesce(SquadApplication.new_birth_date, date(1900, 1, 1))
    query = select(SquadApplication.id).where(
        SquadApplication.type == ApplicationType.NEW_PLAYER,
        SquadApplication.status == ApplicationStatus.PENDING,
        func.lower(SquadApplication.new_last_name) == last_name.strip().lower(),
        func.lower(SquadApplication.new_first_name) == first_name.strip().lower(),
        normalized_birth == (birth_date if birth_date is not None else date(1900, 1, 1)),
    )
    return await session.scalar(query.limit(1)) is not None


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
    is_legionnaire: bool = False,
    today: date | None = None,
    check_window: bool = True,
) -> SquadApplication:
    """Подача заявки. `transfer` уходит прежней команде, `new_player` и `return` — админу.

    Фото нового игрока не передаётся при подаче: его загружают файлом отдельным эндпоинтом
    (`files.set_application_photo`, задача 4.2).
    """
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
