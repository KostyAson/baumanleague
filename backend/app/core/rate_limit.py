"""Ограничение частоты попыток входа (ТЗ, раздел 11).

Счётчик живёт в памяти одного процесса uvicorn: ключ — пара (IP клиента, логин), учитываются
только неудачные попытки. Это осознанное ограничение: при нескольких воркерах (задача 8.1)
счётчик нужно перенести в общее хранилище. Соглашение записано в README.
"""

import time
from collections import deque
from collections.abc import Callable

from app.core.config import settings

# Ключ счётчика: IP клиента и логин, по которым считаются попытки.
LimitKey = tuple[str, str]


class LoginRateLimiter:
    """Скользящее окно неудачных попыток входа для ключа (IP, логин)."""

    def __init__(
        self,
        *,
        max_attempts: int | None = None,
        window_seconds: float | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_attempts = (
            settings.login_rate_limit_attempts if max_attempts is None else max_attempts
        )
        self._window = (
            settings.login_rate_limit_window_seconds if window_seconds is None else window_seconds
        )
        self._clock = clock
        self._failures: dict[LimitKey, deque[float]] = {}

    def _prune(self, now: float) -> None:
        """Удаляет протухшие отметки и пустые ключи, чтобы словарь не рос бесконечно.

        Без этого ключи (IP, логин), окно которых истекло, оставались бы в памяти навсегда:
        у долго живущего процесса это утечка. Чистим все ключи на каждой операции — ключей
        немного, и проход дешёвый.
        """
        threshold = now - self._window
        for key, timestamps in list(self._failures.items()):
            while timestamps and timestamps[0] <= threshold:
                timestamps.popleft()
            if not timestamps:
                del self._failures[key]

    def is_blocked(self, key: LimitKey) -> bool:
        """True, если набрано предельное число неудачных попыток за окно."""
        now = self._clock()
        self._prune(now)
        timestamps = self._failures.get(key)
        return timestamps is not None and len(timestamps) >= self._max_attempts

    def register_failure(self, key: LimitKey) -> None:
        """Отметить неудачную попытку входа."""
        now = self._clock()
        self._prune(now)
        self._failures.setdefault(key, deque()).append(now)

    def reset(self, key: LimitKey) -> None:
        """Сбросить счётчик (например, после успешного входа)."""
        self._failures.pop(key, None)

    def clear(self) -> None:
        """Полная очистка счётчиков (используется в тестах)."""
        self._failures.clear()


# Общий ограничитель для приложения: счётчики разделяются между запросами одного процесса.
login_rate_limiter = LoginRateLimiter()
