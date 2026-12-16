"""Подача и отмена заявок (ТЗ, 6.1–6.3, 6.8)."""

from datetime import date

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, PermissionDeniedError
from app.models import Season, Team
from app.models.enums import ApplicationStatus, ApplicationType
from app.services import applications as apps
from app.services import squads
from tests.factories import make_membership, make_player, make_season, make_team, make_window

SEASON_START = date(2026, 9, 1)
IN_WINDOW = date(2026, 9, 10)
OUT_OF_WINDOW = date(2026, 10, 20)


@pytest.fixture
async def season(session: AsyncSession) -> Season:
    season = await make_season(
        session, year=2026, start_date=SEASON_START, end_date=date(2026, 12, 30), is_current=True
    )
    await make_window(session, season, date(2026, 9, 5), date(2026, 9, 15))
    return season


async def member(session: AsyncSession, team: Team, season: Season, **kw):
    player = await make_player(session, **kw)
    await make_membership(session, player, team, season, joined_on=SEASON_START)
    return player


async def submit(session: AsyncSession, team: Team, kind: ApplicationType, **kw):
    kw.setdefault("today", IN_WINDOW)
    return await apps.submit_application(
        session, team_id=team.id, application_type=kind, created_by=None, **kw
    )


async def test_new_player_application_is_pending(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    application = await submit(
        session,
        team,
        ApplicationType.NEW_PLAYER,
        last_name=" Петров ",
        first_name="Пётр",
        birth_date=date(2004, 5, 1),
    )
    assert application.status == ApplicationStatus.PENDING
    assert application.player_id is None  # игрок создаётся при подтверждении
    assert application.new_last_name == "Петров"


async def test_new_player_requires_name(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    with pytest.raises(AppError) as exc:
        await submit(session, team, ApplicationType.NEW_PLAYER, first_name="Пётр")
    assert exc.value.code == "VALIDATION_ERROR"


async def test_transfer_goes_to_source_team(session: AsyncSession, season: Season) -> None:
    team, source = await make_team(session), await make_team(session)
    player = await member(session, source, season)
    application = await submit(session, team, ApplicationType.TRANSFER, player_id=player.id)
    assert application.status == ApplicationStatus.AWAITING_CONSENT
    assert application.from_team_id == source.id


async def test_return_goes_to_admin(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    player = await make_player(session)
    application = await submit(session, team, ApplicationType.RETURN, player_id=player.id)
    assert application.status == ApplicationStatus.PENDING


async def test_return_requires_free_agent_and_transfer_requires_member(
    session: AsyncSession, season: Season
) -> None:
    team, source = await make_team(session), await make_team(session)
    member_player = await member(session, source, season)
    free = await make_player(session)
    with pytest.raises(AppError) as exc:
        await submit(session, team, ApplicationType.RETURN, player_id=member_player.id)
    assert exc.value.code == "PLAYER_NOT_FREE_AGENT"
    with pytest.raises(AppError) as exc:
        await submit(session, team, ApplicationType.TRANSFER, player_id=free.id)
    assert exc.value.code == "PLAYER_IS_FREE_AGENT"
    with pytest.raises(AppError) as exc:
        await submit(session, source, ApplicationType.TRANSFER, player_id=member_player.id)
    assert exc.value.code == "SAME_TEAM"


async def test_one_unresolved_application_per_player(session: AsyncSession, season: Season) -> None:
    team, other = await make_team(session), await make_team(session)
    player = await make_player(session)
    await submit(session, team, ApplicationType.RETURN, player_id=player.id)
    with pytest.raises(AppError) as exc:
        await submit(session, other, ApplicationType.RETURN, player_id=player.id)
    assert exc.value.code == "PLAYER_HAS_PENDING_APPLICATION"


async def test_window_closed_after_season_start(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    player = await make_player(session)
    with pytest.raises(AppError) as exc:
        await submit(
            session, team, ApplicationType.RETURN, player_id=player.id, today=OUT_OF_WINDOW
        )
    assert exc.value.code == "TRANSFER_WINDOW_CLOSED"
    assert exc.value.status_code == 409


async def test_applications_are_free_before_season_start(
    session: AsyncSession, season: Season
) -> None:
    team = await make_team(session)
    player = await make_player(session)
    await submit(
        session, team, ApplicationType.RETURN, player_id=player.id, today=date(2026, 8, 1)
    )


async def test_new_player_duplicate_suggests_return_or_transfer(
    session: AsyncSession, season: Season
) -> None:
    team, source = await make_team(session), await make_team(session)
    born = date(2003, 3, 3)
    await member(session, source, season, last_name="Сидоров", first_name="Сергей", birth_date=born)
    free = await make_player(session, last_name="Кузнецов", first_name="Олег", birth_date=born)

    # найден игрок, состоящий в команде: предлагаем переход (регистр не важен)
    with pytest.raises(AppError) as exc:
        await submit(
            session,
            team,
            ApplicationType.NEW_PLAYER,
            last_name="сидоров",
            first_name="СЕРГЕЙ",
            birth_date=born,
        )
    assert exc.value.code == "PLAYER_ALREADY_IN_TEAM"

    # свободный агент: предлагаем возвращение
    with pytest.raises(AppError) as exc:
        await submit(
            session,
            team,
            ApplicationType.NEW_PLAYER,
            last_name=free.last_name,
            first_name=free.first_name,
            birth_date=born,
        )
    assert exc.value.code == "PLAYER_DUPLICATE_FREE_AGENT"

    # другая дата рождения — это другой человек
    await submit(
        session,
        team,
        ApplicationType.NEW_PLAYER,
        last_name=free.last_name,
        first_name=free.first_name,
        birth_date=date(2001, 1, 1),
    )


async def test_one_pending_new_player_application_per_person(
    session: AsyncSession, season: Season
) -> None:
    """Одна нерассмотренная заявка new_player на человека: две команды, одна дважды."""
    team, other = await make_team(session), await make_team(session)
    born = date(2003, 3, 3)

    await submit(
        session, team, ApplicationType.NEW_PLAYER,
        last_name="Иванов", first_name="Иван", birth_date=born,
    )  # fmt: skip
    # та же команда повторно
    with pytest.raises(AppError) as exc:
        await submit(
            session, team, ApplicationType.NEW_PLAYER,
            last_name="Иванов", first_name="Иван", birth_date=born,
        )  # fmt: skip
    assert exc.value.code == "PLAYER_HAS_PENDING_APPLICATION"
    # другая команда — тот же человек (регистр не важен)
    with pytest.raises(AppError) as exc:
        await submit(
            session, other, ApplicationType.NEW_PLAYER,
            last_name="иванов", first_name="ИВАН", birth_date=born,
        )  # fmt: skip
    assert exc.value.code == "PLAYER_HAS_PENDING_APPLICATION"
    # другая дата рождения — другой человек
    await submit(
        session, other, ApplicationType.NEW_PLAYER,
        last_name="Иванов", first_name="Иван", birth_date=date(2001, 1, 1),
    )  # fmt: skip
    # без даты рождения — тоже отдельный человек (сравнение с 1900-01-01)
    await submit(
        session, other, ApplicationType.NEW_PLAYER, last_name="Иванов", first_name="Иван"
    )
    with pytest.raises(AppError) as exc:
        await submit(
            session, team, ApplicationType.NEW_PLAYER, last_name="Иванов", first_name="Иван"
        )
    assert exc.value.code == "PLAYER_HAS_PENDING_APPLICATION"


async def test_rejected_new_player_application_frees_the_name(
    session: AsyncSession, season: Season
) -> None:
    """Отклонённая заявка new_player не мешает подать новую на того же человека."""
    team, other = await make_team(session), await make_team(session)
    born = date(2004, 4, 4)
    first = await submit(
        session, team, ApplicationType.NEW_PLAYER,
        last_name="Петров", first_name="Пётр", birth_date=born,
    )  # fmt: skip
    first.status = ApplicationStatus.REJECTED
    await session.flush()

    await submit(
        session, other, ApplicationType.NEW_PLAYER,
        last_name="Петров", first_name="Пётр", birth_date=born,
    )  # fmt: skip


async def test_find_duplicates_for_admin(session: AsyncSession) -> None:
    born = date(2002, 2, 2)
    p1 = await make_player(session, last_name="Дубль", first_name="Иван", birth_date=born)
    await make_player(session, last_name="Дубль", first_name="Иван", birth_date=date(2000, 1, 1))
    found = await apps.find_duplicate_players(session, "дубль", " иван ", born)
    assert [p.id for p in found] == [p1.id]
    assert await apps.find_duplicate_players(session, "Дубль", "Иван", None) == []


# --- Легионеры (6.8) ---


async def test_legionnaire_application_blocked_by_roster(
    session: AsyncSession, season: Season
) -> None:
    team = await make_team(session)
    await member(session, team, season, is_legionnaire=True)
    with pytest.raises(AppError) as exc:
        await submit(
            session,
            team,
            ApplicationType.NEW_PLAYER,
            last_name="Новый",
            first_name="Легионер",
            is_legionnaire=True,
        )
    assert exc.value.code == "LEGIONNAIRE_LIMIT"
    # обычный игрок проходит
    await submit(session, team, ApplicationType.NEW_PLAYER, last_name="Обычный", first_name="Игрок")


async def test_legionnaire_application_blocked_by_pending_application(
    session: AsyncSession, season: Season
) -> None:
    team = await make_team(session)
    first = await submit(
        session, team, ApplicationType.NEW_PLAYER, last_name="Первый", first_name="Л", is_legionnaire=True
    )
    with pytest.raises(AppError) as exc:
        await submit(
            session, team, ApplicationType.NEW_PLAYER, last_name="Второй", first_name="Л", is_legionnaire=True
        )
    assert exc.value.code == "LEGIONNAIRE_LIMIT"

    # после отмены первой заявки можно заявить другого
    await apps.cancel_application(session, first.id, actor_id=None, team_id=team.id)
    await submit(
        session, team, ApplicationType.NEW_PLAYER, last_name="Второй", first_name="Л", is_legionnaire=True
    )


async def test_legionnaire_limit_applies_to_return_and_transfer(
    session: AsyncSession, season: Season
) -> None:
    team, source = await make_team(session), await make_team(session)
    await member(session, team, season, is_legionnaire=True)
    free_legionnaire = await make_player(session, is_legionnaire=True)
    in_other_team = await member(session, source, season, is_legionnaire=True)
    for kind, player in (
        (ApplicationType.RETURN, free_legionnaire),
        (ApplicationType.TRANSFER, in_other_team),
    ):
        with pytest.raises(AppError) as exc:
            await submit(session, team, kind, player_id=player.id)
        assert exc.value.code == "LEGIONNAIRE_LIMIT"


async def test_legionnaire_pending_application_counts_for_existing_player(
    session: AsyncSession, season: Season
) -> None:
    team = await make_team(session)
    first = await make_player(session, is_legionnaire=True)
    second = await make_player(session, is_legionnaire=True)
    await submit(session, team, ApplicationType.RETURN, player_id=first.id)
    with pytest.raises(AppError) as exc:
        await submit(session, team, ApplicationType.RETURN, player_id=second.id)
    assert exc.value.code == "LEGIONNAIRE_LIMIT"


async def test_released_legionnaire_frees_the_slot(session: AsyncSession, season: Season) -> None:
    team = await make_team(session)
    legionnaire = await member(session, team, season, is_legionnaire=True)
    await squads.release_player(session, legionnaire.id, actor_id=None, today=IN_WINDOW)
    await submit(
        session, team, ApplicationType.NEW_PLAYER, last_name="Другой", first_name="Л", is_legionnaire=True
    )


# --- Отмена ---


async def test_cancel_by_owner_team_only(session: AsyncSession, season: Season) -> None:
    team, other = await make_team(session), await make_team(session)
    player = await make_player(session)
    application = await submit(session, team, ApplicationType.RETURN, player_id=player.id)
    with pytest.raises(PermissionDeniedError):
        await apps.cancel_application(session, application.id, actor_id=None, team_id=other.id)
    cancelled = await apps.cancel_application(
        session, application.id, actor_id=None, team_id=team.id
    )
    assert cancelled.status == ApplicationStatus.CANCELLED
    # повторно отменить нельзя, но по игроку можно подать новую заявку
    with pytest.raises(AppError) as exc:
        await apps.cancel_application(session, application.id, actor_id=None, team_id=team.id)
    assert exc.value.code == "APPLICATION_ALREADY_DECIDED"
    await submit(session, other, ApplicationType.RETURN, player_id=player.id)


async def test_cancel_transfer_in_consent_declined(session: AsyncSession, season: Season) -> None:
    team, source = await make_team(session), await make_team(session)
    player = await member(session, source, season)
    application = await submit(session, team, ApplicationType.TRANSFER, player_id=player.id)
    application.status = ApplicationStatus.CONSENT_DECLINED
    await session.flush()
    cancelled = await apps.cancel_application(session, application.id, actor_id=None)
    assert cancelled.status == ApplicationStatus.CANCELLED


async def test_released_player_can_return_via_application(
    session: AsyncSession, season: Season
) -> None:
    team, other = await make_team(session), await make_team(session)
    player = await member(session, team, season)
    await squads.release_player(session, player.id, actor_id=None, today=IN_WINDOW)
    application = await submit(session, other, ApplicationType.RETURN, player_id=player.id)
    assert application.status == ApplicationStatus.PENDING


async def test_application_for_player_captain_of_another_team(
    session: AsyncSession, season: Season
) -> None:
    """Капитан может играть за другую команду или быть свободным агентом (ТЗ, 4.2)."""
    captain_team, source, applicant = [await make_team(session) for _ in range(3)]
    free_captain = await make_player(session)
    captain_team.captain_player_id = free_captain.id
    in_team_captain = await member(session, source, season)
    other_team = await make_team(session)
    other_team.captain_player_id = in_team_captain.id
    await session.flush()

    # капитан другой команды, свободный агент: заявка на возвращение принимается
    return_application = await submit(
        session, applicant, ApplicationType.RETURN, player_id=free_captain.id
    )
    assert return_application.status == ApplicationStatus.PENDING

    # капитан другой команды, состоит в третьей: заявка на переход принимается
    transfer_application = await submit(
        session, applicant, ApplicationType.TRANSFER, player_id=in_team_captain.id
    )
    assert transfer_application.status == ApplicationStatus.AWAITING_CONSENT
    assert transfer_application.from_team_id == source.id
