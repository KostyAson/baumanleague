"""Схемы аккаунтов судей и админов для панели админа (ТЗ, разделы 4.3, 10; задача 4.2).

Пароль генерируется на сервере и показывается один раз — в ответе на создание и на сброс пароля.
"""

from pydantic import BaseModel, ConfigDict

from app.models.enums import UserRole


class UserOut(BaseModel):
    """Штатный аккаунт (судья или админ) в списке и в ответе на правку (ТЗ, 4.3)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    login: str
    full_name: str | None = None
    role: UserRole
    is_active: bool


class UserCreate(BaseModel):
    """Создание аккаунта судьи или админа. Пароль не передаётся — его генерирует сервер."""

    login: str
    full_name: str | None = None
    role: UserRole


class UserUpdate(BaseModel):
    """Правка аккаунта: ФИО и блокировка. `login` и `role` неизменяемы (ТЗ, 4.3)."""

    full_name: str | None = None
    is_active: bool | None = None


class CreatedUserOut(UserOut):
    """Созданный аккаунт и сгенерированный пароль (показывается один раз)."""

    password: str


class PasswordOut(BaseModel):
    """Логин и новый пароль после сброса (показывается один раз)."""

    login: str
    password: str
