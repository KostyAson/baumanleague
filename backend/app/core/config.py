from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://bauman:bauman@localhost:5432/bauman_league"
    test_database_url: str = "postgresql+psycopg://bauman:bauman@localhost:5432/bauman_league_test"

    jwt_secret: str = "dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 30
    refresh_token_ttl_days: int = 14

    # Ограничение частоты попыток входа: неудачных попыток на пару (IP, логин) за окно.
    # Счётчик живёт в памяти процесса uvicorn; при нескольких воркерах нужен общий store (README).
    login_rate_limit_attempts: int = 5
    login_rate_limit_window_seconds: int = 300

    # Минимальная длина нового пароля (ТЗ, 4.1)
    min_password_length: int = 8

    media_dir: Path = Path("media")
    private_dir: Path = Path("private")

    # Лимиты загружаемых файлов (ТЗ, 6.9, 6.10)
    image_max_bytes: int = 5 * 1024 * 1024  # изображения: логотип, фото команды и игрока
    document_max_bytes: int = 10 * 1024 * 1024  # документы заявок
    max_application_documents: int = 5  # документов на одну заявку

    cors_origins: list[str] = ["http://localhost:5173"]
    debug: bool = False

    # Часовой пояс для дат матчей: «дата матча» = дата scheduled_at в этом поясе (ТЗ, 3.7)
    timezone: str = "Europe/Moscow"

    api_prefix: str = "/api/v1"

    @property
    def media_path(self) -> Path:
        return self._resolve(self.media_dir)

    @property
    def private_path(self) -> Path:
        return self._resolve(self.private_dir)

    @staticmethod
    def _resolve(path: Path) -> Path:
        return path if path.is_absolute() else BACKEND_DIR / path


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
