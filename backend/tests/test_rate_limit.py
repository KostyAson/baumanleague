"""Ограничение частоты попыток входа: скользящее окно и очистка протухших ключей (ТЗ, 11)."""

from app.core.rate_limit import LoginRateLimiter


class FakeClock:
    """Ручные часы, чтобы проверять окно без ожидания."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_blocks_after_max_attempts_and_resets() -> None:
    limiter = LoginRateLimiter(max_attempts=3, window_seconds=60, clock=FakeClock())
    key = ("127.0.0.1", "cap")

    assert not limiter.is_blocked(key)
    for _ in range(3):
        limiter.register_failure(key)
    assert limiter.is_blocked(key)

    limiter.reset(key)
    assert not limiter.is_blocked(key)


def test_window_slides_and_frees_the_key() -> None:
    clock = FakeClock()
    limiter = LoginRateLimiter(max_attempts=2, window_seconds=60, clock=clock)
    key = ("127.0.0.1", "cap")

    limiter.register_failure(key)
    clock.advance(30)
    limiter.register_failure(key)
    assert limiter.is_blocked(key)

    clock.advance(61)  # обе попытки вышли из окна
    assert not limiter.is_blocked(key)
    assert limiter._failures == {}  # ключ вычищен из памяти


def test_stale_keys_do_not_accumulate() -> None:
    clock = FakeClock()
    limiter = LoginRateLimiter(max_attempts=5, window_seconds=60, clock=clock)

    for i in range(100):
        limiter.register_failure((f"10.0.0.{i}", "cap"))
    assert len(limiter._failures) == 100

    clock.advance(61)
    fresh = ("127.0.0.1", "other")
    limiter.register_failure(fresh)
    assert list(limiter._failures) == [fresh]  # остались только свежие ключи

    clock.advance(61)
    assert not limiter.is_blocked(fresh)  # is_blocked тоже чистит
    assert limiter._failures == {}
