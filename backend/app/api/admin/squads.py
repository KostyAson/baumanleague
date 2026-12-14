"""Панель админа: прямые операции с составами (ТЗ, разделы 6.4, 6.5, 6.8; задача 4.5).

Доступ только для роли `admin`. Админ добавляет, переводит и исключает игроков без заявки и без
проверки трансферного окна; операции выполняются в транзакции и пишутся в аудит.
"""

from fastapi import APIRouter, status

from app.api.deps import AdminUser, SessionDep
from app.schemas.common import ErrorResponse
from app.schemas.squad import (
    MembershipOut,
    ShirtNumberUpdate,
    SquadAddRequest,
    SquadReleaseRequest,
    SquadTransferRequest,
    SquadUndoReleaseRequest,
)
from app.services import players, squads

router = APIRouter(prefix="/admin/squads", tags=["admin: squads"])

_ERRORS = {
    400: {"model": ErrorResponse, "description": "Некорректные данные"},
    404: {"model": ErrorResponse, "description": "Игрок, команда или членство не найдены"},
    409: {"model": ErrorResponse, "description": "Конфликт (лимит легионеров, статус игрока)"},
    422: {"model": ErrorResponse, "description": "Ошибка валидации"},
}


@router.post(
    "/add",
    response_model=MembershipOut,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Включить свободного агента в команду",
)
async def add_player(
    payload: SquadAddRequest, session: SessionDep, admin: AdminUser
) -> MembershipOut:
    """Прямая операция админа: добавить свободного агента в команду (ТЗ, 6.5)."""
    membership = await squads.add_player_to_team(
        session,
        payload.player_id,
        payload.team_id,
        actor_id=admin.id,
        shirt_number=payload.shirt_number,
    )
    result = MembershipOut.model_validate(membership)
    await session.commit()
    return result


@router.post(
    "/transfer",
    response_model=MembershipOut,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Перевести игрока в другую команду",
)
async def transfer_player(
    payload: SquadTransferRequest, session: SessionDep, admin: AdminUser
) -> MembershipOut:
    """Прямой переход из команды в команду (ТЗ, 6.5)."""
    membership = await squads.transfer_player(
        session,
        payload.player_id,
        payload.to_team_id,
        actor_id=admin.id,
        shirt_number=payload.shirt_number,
    )
    result = MembershipOut.model_validate(membership)
    await session.commit()
    return result


@router.post(
    "/release",
    response_model=MembershipOut,
    responses=_ERRORS,
    summary="Исключить игрока из состава",
)
async def release_player(
    payload: SquadReleaseRequest, session: SessionDep, admin: AdminUser
) -> MembershipOut:
    """Исключение без подтверждения и вне трансферного окна (ТЗ, 6.4)."""
    membership = await squads.release_player(
        session, payload.player_id, actor_id=admin.id
    )
    result = MembershipOut.model_validate(membership)
    await session.commit()
    return result


@router.post(
    "/undo-release",
    response_model=MembershipOut,
    responses=_ERRORS,
    summary="Отменить исключение игрока",
)
async def undo_release(
    payload: SquadUndoReleaseRequest, session: SessionDep, admin: AdminUser
) -> MembershipOut:
    """Восстановление игрока, если он ещё не вступил в другую команду (ТЗ, 6.4)."""
    membership = await squads.undo_release(session, payload.player_id, actor_id=admin.id)
    result = MembershipOut.model_validate(membership)
    await session.commit()
    return result


@router.patch(
    "/{membership_id}",
    response_model=MembershipOut,
    responses=_ERRORS,
    summary="Изменить номер игрока в заявке",
)
async def set_shirt_number(
    membership_id: int, payload: ShirtNumberUpdate, session: SessionDep, admin: AdminUser
) -> MembershipOut:
    """Номер игрока в заявке команды; `null` очищает номер (ТЗ, раздел 5, п. 7)."""
    membership = await players.set_shirt_number(
        session, membership_id, payload.shirt_number, actor_id=admin.id
    )
    result = MembershipOut.model_validate(membership)
    await session.commit()
    return result
