"""Журнал аудита: выборка с фильтрами и пагинацией (ТЗ, 4.3; задача 4.2)."""

from datetime import date, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import UserRole
from app.services import audit as audit_service
from tests.factories import make_user


async def test_list_audit_logs_newest_first_and_pagination(session: AsyncSession) -> None:
    for index in range(3):
        await audit_service.log_action(session, None, f"action.{index}", "entity", index)

    items, total = await audit_service.list_audit_logs(session)

    assert total == 3
    assert [entry.action for entry in items] == ["action.2", "action.1", "action.0"]

    page, total = await audit_service.list_audit_logs(session, limit=2, offset=1)
    assert total == 3
    assert [entry.action for entry in page] == ["action.1", "action.0"]


async def test_list_audit_logs_filters(session: AsyncSession) -> None:
    user = await make_user(session, login="adm", role=UserRole.ADMIN)
    await audit_service.log_action(session, user.id, "team.create", "team", 1)
    await audit_service.log_action(session, user.id, "team.update", "team", 1)
    await audit_service.log_action(session, None, "venue.create", "venue", 2)

    by_user, total = await audit_service.list_audit_logs(session, user_id=user.id)
    assert total == 2 and {entry.action for entry in by_user} == {"team.create", "team.update"}

    by_action, total = await audit_service.list_audit_logs(session, action="venue.create")
    assert total == 1 and by_action[0].entity == "venue"

    by_entity, total = await audit_service.list_audit_logs(session, entity="team")
    assert total == 2


async def test_list_audit_logs_date_filter(session: AsyncSession) -> None:
    await audit_service.log_action(session, None, "x", "y", 1)
    today = date.today()

    inside, total = await audit_service.list_audit_logs(
        session, date_from=today - timedelta(days=1), date_to=today + timedelta(days=1)
    )
    assert total == 1 and inside[0].action == "x"

    future, total = await audit_service.list_audit_logs(session, date_from=today + timedelta(days=1))
    assert total == 0 and future == []

    past, total = await audit_service.list_audit_logs(session, date_to=today - timedelta(days=1))
    assert total == 0 and past == []
