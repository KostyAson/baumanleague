"""Панель капитана: команда, логотип и фото, капитан, игроки, исключение
(ТЗ, 4.1–4.3, 6.4, 6.10, раздел 14 п. 1; задачи 4.9, 1.1 плана исправлений).

Доступ только для аккаунта команды (роль `captain`): зависимости `CurrentUser` и `CaptainTeam`.
Аккаунт действует только в рамках своей команды (`user.team_id`).
"""

from fastapi import APIRouter, File, Response, UploadFile, status

from app.api.deps import CaptainTeam, CurrentUser, SessionDep
from app.core.errors import PermissionDeniedError
from app.schemas.common import ErrorResponse, MediaFileOut
from app.schemas.player import PlayerAdminOut, PlayerUpdate
from app.schemas.season import DivisionRef, PlayerRef
from app.schemas.squad import MembershipOut
from app.schemas.team import CaptainSquadPlayer, CaptainTeamOut, TeamCaptainUpdate
from app.services import files, players, queries, squads
from app.services import teams as teams_service

router = APIRouter(prefix="/captain", tags=["captain: team"])

_ERRORS = {
    400: {"model": ErrorResponse, "description": "Некорректные данные"},
    403: {"model": ErrorResponse, "description": "Игрок не из вашего состава"},
    404: {"model": ErrorResponse, "description": "Игрок или команда не найдены"},
    409: {"model": ErrorResponse, "description": "Конфликт (игрок — капитан другой команды)"},
    422: {"model": ErrorResponse, "description": "Ошибка валидации или файла"},
}


async def _team_out(session: SessionDep, team) -> CaptainTeamOut:
    """Команда, дивизион, капитан и текущий состав (ТЗ, 4.3; задача 4.9)."""
    captain = await queries.get_team_captain(session, team)
    division = await queries.get_team_current_division(session, team.id)
    squad = await queries.get_active_squad(session, team.id)
    return CaptainTeamOut(
        id=team.id,
        name=team.name,
        short_name=team.short_name,
        logo_url=team.logo_url,
        photo_url=team.photo_url,
        captain=PlayerRef.model_validate(captain) if captain else None,
        division=DivisionRef.model_validate(division) if division else None,
        players=[
            CaptainSquadPlayer(
                membership_id=entry.membership.id,
                player=PlayerRef.model_validate(entry.player),
                shirt_number=entry.membership.shirt_number,
                photo_url=entry.player.photo_url,
                birth_date=entry.player.birth_date,
                is_legionnaire=entry.player.is_legionnaire,
            )
            for entry in squad
        ],
    )


async def _ensure_own_squad_player(session: SessionDep, team, player_id: int) -> None:
    """Загружать фото можно только игроку своего текущего состава (ТЗ, 4.3)."""
    membership = await squads.get_active_membership(session, player_id)
    if membership is None or membership.team_id != team.id:
        raise PermissionDeniedError("Игрок не состоит в вашей команде", code="PLAYER_NOT_IN_TEAM")


@router.get("/team", response_model=CaptainTeamOut, summary="Моя команда: состав и капитан")
async def get_my_team(session: SessionDep, team: CaptainTeam) -> CaptainTeamOut:
    """Команда аккаунта, её дивизион, капитан и активный состав (ТЗ, 4.3)."""
    return await _team_out(session, team)


@router.put(
    "/team/captain",
    response_model=CaptainTeamOut,
    responses=_ERRORS,
    summary="Назначить, сменить или снять капитана команды",
)
async def set_team_captain(
    payload: TeamCaptainUpdate,
    session: SessionDep,
    user: CurrentUser,
    team: CaptainTeam,
) -> CaptainTeamOut:
    """Аккаунт команды меняет капитана своей команды (ТЗ, раздел 14 п. 1).

    Капитан может не состоять в команде и играть за другую (ТЗ, 4.2); игрок — капитан только
    одной команды (`PLAYER_ALREADY_CAPTAIN`). `player_id = null` снимает капитана.
    """
    await teams_service.set_captain(
        session, team.id, payload.player_id, actor_id=user.id
    )
    result = await _team_out(session, team)
    await session.commit()
    return result


@router.put(
    "/team/logo",
    response_model=MediaFileOut,
    responses=_ERRORS,
    summary="Загрузить логотип команды",
)
async def upload_logo(
    session: SessionDep, user: CurrentUser, team: CaptainTeam, file: UploadFile = File(...)
) -> MediaFileOut:
    """Логотип JPG/PNG/WebP до 5 МБ; старый файл удаляется после commit (ТЗ, 6.10)."""
    stored = await files.set_team_logo(session, team.id, file.file, actor_id=user.id)
    await session.commit()
    files.delete_media(stored.old_path)
    return MediaFileOut(url=stored.url)


@router.put(
    "/team/photo",
    response_model=MediaFileOut,
    responses=_ERRORS,
    summary="Загрузить общее фото команды",
)
async def upload_photo(
    session: SessionDep, user: CurrentUser, team: CaptainTeam, file: UploadFile = File(...)
) -> MediaFileOut:
    """Общее фото JPG/PNG/WebP до 5 МБ; старый файл удаляется после commit (ТЗ, 6.10)."""
    stored = await files.set_team_photo(session, team.id, file.file, actor_id=user.id)
    await session.commit()
    files.delete_media(stored.old_path)
    return MediaFileOut(url=stored.url)


@router.delete(
    "/team/photo",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
    summary="Удалить общее фото команды",
)
async def delete_photo(session: SessionDep, user: CurrentUser, team: CaptainTeam) -> Response:
    """Удаление общего фото; файл удаляется после commit (ТЗ, 6.10)."""
    old_path = await files.delete_team_photo(session, team.id, actor_id=user.id)
    await session.commit()
    files.delete_media(old_path)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch(
    "/players/{player_id}",
    response_model=PlayerAdminOut,
    responses=_ERRORS,
    summary="Правка ФИО и даты рождения игрока своего состава",
)
async def update_player(
    player_id: int,
    payload: PlayerUpdate,
    session: SessionDep,
    user: CurrentUser,
    team: CaptainTeam,
) -> PlayerAdminOut:
    """Правка ФИО и даты рождения без подтверждения, только для своего состава (ТЗ, 4.3).

    Признак «легионер» через эту функцию не меняется (`VALIDATION_ERROR`).
    """
    data = payload.model_dump(exclude_unset=True)
    player = await players.update_player(
        session, player_id, data, team_id=team.id, actor_id=user.id
    )
    result = PlayerAdminOut.model_validate(player)
    await session.commit()
    return result


@router.put(
    "/players/{player_id}/photo",
    response_model=MediaFileOut,
    responses=_ERRORS,
    summary="Загрузить фото игрока своего состава",
)
async def upload_player_photo(
    player_id: int,
    session: SessionDep,
    user: CurrentUser,
    team: CaptainTeam,
    file: UploadFile = File(...),
) -> MediaFileOut:
    """Фото JPG/PNG/WebP до 5 МБ, только для игрока своего состава (ТЗ, 4.3, 6.10)."""
    await _ensure_own_squad_player(session, team, player_id)
    stored = await files.set_player_photo(session, player_id, file.file, actor_id=user.id)
    await session.commit()
    files.delete_media(stored.old_path)
    return MediaFileOut(url=stored.url)


@router.post(
    "/players/{player_id}/release",
    response_model=MembershipOut,
    responses=_ERRORS,
    summary="Исключить игрока из своего состава",
)
async def release_player(
    player_id: int, session: SessionDep, user: CurrentUser, team: CaptainTeam
) -> MembershipOut:
    """Исключение из состава без подтверждения и вне окна; только свой игрок (ТЗ, 6.4)."""
    membership = await squads.release_player(
        session, player_id, actor_id=user.id, team_id=team.id
    )
    result = MembershipOut.model_validate(membership)
    await session.commit()
    return result
