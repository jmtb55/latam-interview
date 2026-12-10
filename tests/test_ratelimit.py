from app.ratelimit import Decision, SlidingWindowLimiter


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_allows_up_to_the_limit() -> None:
    limiter = SlidingWindowLimiter(2, 60, clock=FakeClock())

    assert limiter.hit("a") == Decision(allowed=True, remaining=1, reset=60)
    assert limiter.hit("a") == Decision(allowed=True, remaining=0, reset=60)
    assert limiter.hit("a") == Decision(allowed=False, remaining=0, reset=60)


def test_keys_are_independent() -> None:
    limiter = SlidingWindowLimiter(1, 60, clock=FakeClock())

    assert limiter.hit("a").allowed
    assert limiter.hit("b").allowed


def test_window_slides() -> None:
    clock = FakeClock()
    limiter = SlidingWindowLimiter(2, 60, clock=clock)
    limiter.hit("a")
    clock.now += 30
    limiter.hit("a")

    clock.now += 20
    decision = limiter.hit("a")
    assert not decision.allowed
    assert decision.reset == 10

    clock.now += 10
    assert limiter.hit("a") == Decision(allowed=True, remaining=0, reset=30)


def test_rejected_hits_are_not_counted() -> None:
    clock = FakeClock()
    limiter = SlidingWindowLimiter(1, 60, clock=clock)
    limiter.hit("a")
    for _ in range(5):
        limiter.hit("a")

    clock.now += 60
    assert limiter.hit("a").allowed


def test_retry_after_does_not_record() -> None:
    limiter = SlidingWindowLimiter(1, 60, clock=FakeClock())

    assert limiter.retry_after("a") == 0
    assert limiter.retry_after("a") == 0
    limiter.hit("a")
    assert limiter.retry_after("a") == 60


def test_reset_clears_state() -> None:
    limiter = SlidingWindowLimiter(1, 60, clock=FakeClock())
    limiter.hit("a")

    limiter.reset()

    assert limiter.hit("a").allowed


def test_stale_keys_are_evicted_when_full() -> None:
    clock = FakeClock()
    limiter = SlidingWindowLimiter(1, 60, clock=clock, max_keys=2)
    limiter.hit("a")
    limiter.hit("b")
    clock.now += 61

    limiter.hit("c")

    assert set(limiter._events) == {"c"}


def test_memory_stays_bounded_when_every_key_is_active() -> None:
    limiter = SlidingWindowLimiter(5, 60, clock=FakeClock(), max_keys=4)

    for i in range(100):
        limiter.hit(f"ip-{i}")

    assert len(limiter._events) <= 4
