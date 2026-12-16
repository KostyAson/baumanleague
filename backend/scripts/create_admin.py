"""Создание первого админа: `python -m scripts.create_admin [--login admin] [--name "ФИО"]`.

Пароль запрашивается без эха (или берётся из переменной ADMIN_PASSWORD для автоматизации).
Если пароль не введён, генерируется случайный и показывается один раз.
"""

import argparse
import asyncio
import getpass
import os
import sys

from sqlalchemy import select

from app.core.config import settings
from app.core.db import SessionLocal, engine
from app.core.security import generate_password, hash_password
from app.models import User
from app.models.enums import UserRole
from app.services.audit import log_action


async def create_admin(login: str, password: str, full_name: str | None) -> User:
    async with SessionLocal() as session:
        if await session.scalar(select(User.id).where(User.login == login)) is not None:
            raise SystemExit(f"Пользователь с логином «{login}» уже существует")
        admin = User(
            login=login,
            password_hash=hash_password(password),
            full_name=full_name,
            role=UserRole.ADMIN,
        )
        session.add(admin)
        await session.flush()
        await log_action(session, None, "user.create", "user", admin.id, {"login": login, "role": "admin"})
        await session.commit()
        return admin


def _read_password() -> tuple[str, bool]:
    """Возвращает (пароль, был ли он сгенерирован)."""
    if env_password := os.environ.get("ADMIN_PASSWORD"):
        return env_password, False
    password = getpass.getpass("Пароль (Enter — сгенерировать): ")
    if not password:
        return generate_password(), True
    if getpass.getpass("Повторите пароль: ") != password:
        raise SystemExit("Пароли не совпадают")
    return password, False


async def main() -> None:
    parser = argparse.ArgumentParser(description="Создать админа")
    parser.add_argument("--login", default="admin")
    parser.add_argument("--name", default=None, help="ФИО")
    args = parser.parse_args()

    password, generated = _read_password()
    if len(password) < settings.min_password_length:
        raise SystemExit(f"Пароль короче {settings.min_password_length} символов")

    try:
        await create_admin(args.login, password, args.name)
    finally:
        await engine.dispose()

    print(f"Админ «{args.login}» создан.")
    if generated:
        print(f"Сгенерированный пароль (показывается один раз): {password}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(1)
