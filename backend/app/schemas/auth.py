"""Схемы авторизации (ТЗ, разделы 4.1, 10, 11)."""

from pydantic import BaseModel, ConfigDict

from app.models.enums import UserRole


class LoginRequest(BaseModel):
    """Данные входа: логин и пароль."""

    login: str
    password: str


class RefreshRequest(BaseModel):
    """Обновление пары токенов по refresh-токену."""

    refresh_token: str


class ChangePasswordRequest(BaseModel):
    """Смена пароля: старый пароль и новый (проверку длины делает сервис)."""

    old_password: str
    new_password: str


class TokenPair(BaseModel):
    """Ответ входа и обновления: два токена и время жизни access в секундах."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class CurrentUserOut(BaseModel):
    """Профиль текущего пользователя (ответ `GET /auth/me`)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    login: str
    full_name: str | None = None
    role: UserRole
    team_id: int | None = None
    is_active: bool
