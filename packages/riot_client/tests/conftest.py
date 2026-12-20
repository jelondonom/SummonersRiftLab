"""Fixtures comunes: reloj falso y HTTP simulado. Sin red, sin esperas y sin `.env`."""

import asyncio
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from pydantic import SecretStr
from srl_riot_client import RateLimiter, RiotClient, RiotSettings

# Key inventada: no tiene el formato real de Riot (el hook de secretos la rechazaría)
CANARY_KEY = "canary-key-no-real"

Reply = httpx.Response | Exception


class FakeClock:
    """Tiempo virtual: `sleep` avanza el reloj sin esperar."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        target = self.now + seconds
        await asyncio.sleep(0)  # cede el turno, como una espera real
        self.now = max(self.now, target)


class FakeRiot:
    """Transporte que responde en orden. La última respuesta se repite."""

    def __init__(self, clock: FakeClock) -> None:
        self.clock = clock
        self.replies: list[Reply] = [httpx.Response(200, json={})]
        self.requests: list[httpx.Request] = []
        self.times: list[float] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        self.times.append(self.clock())
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        # copia: una respuesta consumida no se puede volver a leer
        return httpx.Response(reply.status_code, headers=reply.headers, content=reply.content)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def riot(clock: FakeClock) -> FakeRiot:
    return FakeRiot(clock)


@pytest.fixture
def settings() -> RiotSettings:
    return RiotSettings(riot_api_key=SecretStr(CANARY_KEY), _env_file=None)  # type: ignore[call-arg]


@pytest.fixture
def make_client(clock: FakeClock, riot: FakeRiot, settings: RiotSettings) -> Callable[..., Any]:
    def build(**limiter_args: Any) -> RiotClient:
        limiter = RateLimiter(
            limiter_args.pop("app_limits", {1: 20, 120: 100}),
            clock=clock,
            sleep=clock.sleep,
            **limiter_args,
        )
        return RiotClient(settings, limiter=limiter, transport=httpx.MockTransport(riot))

    return build


@pytest.fixture
def client(make_client: Callable[..., RiotClient]) -> RiotClient:
    return make_client()
