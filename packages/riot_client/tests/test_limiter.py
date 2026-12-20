"""Tests del rate limiter con reloj falso."""

import asyncio

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from srl_riot_client import RateLimiter

HOST = "americas.api.riotgames.com"


def _limiter(clock, limits, margin=0.25):  # type: ignore[no-untyped-def]
    return RateLimiter(limits, margin=margin, clock=clock, sleep=clock.sleep)


async def _times(limiter, clock, calls, host=HOST, method="m"):  # type: ignore[no-untyped-def]
    """Instantes en que se concede cada llamada, relativos al inicio."""
    start = clock.now
    granted = []
    for _ in range(calls):
        await limiter.acquire(host, method)
        granted.append(clock.now - start)
    return granted


@pytest.mark.anyio
async def test_burst_waits_for_window_plus_margin(clock) -> None:  # type: ignore[no-untyped-def]
    granted = await _times(_limiter(clock, {1: 3}), clock, 7)
    assert granted == [0, 0, 0, 1.25, 1.25, 1.25, 2.5]


@pytest.mark.anyio
async def test_both_app_windows_apply(clock) -> None:  # type: ignore[no-untyped-def]
    granted = await _times(_limiter(clock, {1: 20, 120: 100}), clock, 101)
    assert granted[99] < 120
    assert granted[100] == pytest.approx(120.25)


@given(
    limits=st.dictionaries(st.integers(1, 30), st.integers(1, 8), min_size=1, max_size=3),
    gaps=st.lists(st.floats(0, 5), min_size=1, max_size=40),
)
@settings(deadline=None)
def test_no_window_ever_exceeds_its_limit(limits, gaps) -> None:  # type: ignore[no-untyped-def]
    now = 0.0

    def clock() -> float:
        return now

    async def sleep(seconds: float) -> None:
        nonlocal now
        now += seconds

    async def run() -> list[float]:
        nonlocal now
        limiter = RateLimiter(limits, clock=clock, sleep=sleep)
        granted = []
        for gap in gaps:
            now += gap
            await limiter.acquire(HOST, "m")
            granted.append(now)
        return granted

    granted = asyncio.run(run())
    for seconds, allowed in limits.items():
        for first, later in zip(granted, granted[allowed:], strict=False):
            assert later - first >= seconds  # la llamada N+1 cae fuera de la ventana


@pytest.mark.anyio
async def test_concurrent_callers_share_the_quota(clock) -> None:  # type: ignore[no-untyped-def]
    limiter = _limiter(clock, {1: 2})
    start = clock.now
    granted: list[float] = []

    async def call() -> None:
        await limiter.acquire(HOST, "m")
        granted.append(clock.now - start)

    await asyncio.gather(*(call() for _ in range(5)))
    assert sorted(granted) == [0, 0, 1.25, 1.25, 2.5]


@pytest.mark.anyio
async def test_hosts_do_not_share_quota(clock) -> None:  # type: ignore[no-untyped-def]
    limiter = _limiter(clock, {1: 1})
    await limiter.acquire("la1.api.riotgames.com", "m")
    await limiter.acquire("la2.api.riotgames.com", "m")
    assert clock.sleeps == []


@pytest.mark.anyio
async def test_method_limit_from_headers(clock) -> None:  # type: ignore[no-untyped-def]
    limiter = _limiter(clock, {1: 20})
    await limiter.acquire(HOST, "slow")
    limiter.update_limits(HOST, "slow", {"X-Method-Rate-Limit": "2:10"})
    # La llamada anterior a la cabecera ya cuenta
    assert await _times(limiter, clock, 2, method="slow") == [0, 10.25]
    # Otro método del mismo host no se ve afectado
    assert await _times(limiter, clock, 1, method="other") == [0]


@pytest.mark.anyio
async def test_method_history_survives_app_windows_longer_than_method(clock) -> None:  # type: ignore[no-untyped-def]
    limiter = _limiter(clock, {1: 20, 120: 100})
    await limiter.acquire(HOST, "m")
    clock.now += 60
    await limiter.acquire(HOST, "m")
    limiter.update_limits(HOST, "m", {"x-method-rate-limit": "2:100"})
    assert await _times(limiter, clock, 1) == [pytest.approx(40.25)]


@pytest.mark.anyio
async def test_app_header_overrides_configuration(clock) -> None:  # type: ignore[no-untyped-def]
    limiter = _limiter(clock, {1: 20})
    limiter.update_limits(HOST, "m", {"X-App-Rate-Limit": "1:5"})
    assert await _times(limiter, clock, 2) == [0, 5.25]


@pytest.mark.anyio
@pytest.mark.parametrize("header", ["", "abc", "20", "0:1", "1:0", "-1:5", "1.5:2"])
async def test_malformed_header_keeps_current_limits(clock, header) -> None:  # type: ignore[no-untyped-def]
    limiter = _limiter(clock, {1: 1})
    limiter.update_limits(HOST, "m", {"X-App-Rate-Limit": header})
    assert await _times(limiter, clock, 2) == [0, 1.25]


@pytest.mark.anyio
async def test_block_method_or_host(clock) -> None:  # type: ignore[no-untyped-def]
    limiter = _limiter(clock, {1: 20})
    limiter.block(HOST, "a", 30)
    assert await _times(limiter, clock, 1, method="b") == [0]
    assert await _times(limiter, clock, 1, method="a") == [30]
    limiter.block(HOST, None, 7)
    limiter.block(HOST, None, 2)  # una pausa más corta no acorta la anterior
    assert await _times(limiter, clock, 1, method="b") == [7]


@pytest.mark.parametrize("limits", [{0: 5}, {1: 0}, {-1: 5}])
def test_invalid_configuration(limits: dict[int, int]) -> None:
    with pytest.raises(ValueError):
        RateLimiter(limits)
