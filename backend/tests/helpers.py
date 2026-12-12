import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession


async def expect_integrity_error(session: AsyncSession, *objects: object) -> None:
    """Добавляет объекты в сессию и ожидает, что flush упадёт на ограничении БД.

    Savepoint открывается до добавления объектов (begin_nested сам делает flush, и сбой вне
    savepoint уронил бы всю транзакцию теста). После отката savepoint объекты исчезают из
    сессии, и тест может продолжить проверки.
    """
    savepoint = await session.begin_nested()
    session.add_all(objects)
    with pytest.raises(IntegrityError):
        await session.flush()
    await savepoint.rollback()
