"""Límite de peticiones por IP (ADR 0004, sección 8).

Cubo de fichas en memoria: vale para una sola instancia. La IP no se registra. Detrás de un
proxy, uvicorn solo la toma de las cabeceras si el proxy está en `--forwarded-allow-ips`.
"""

import math
import time
from collections import OrderedDict
from collections.abc import Callable

from srl_schemas.api import ErrorCode
from starlette.types import ASGIApp, Receive, Scope, Send

from srl_api.errors import error_response

MAX_CLIENTS = 10_000  # techo de memoria: se olvida primero al que lleva más sin pedir


class RateLimitMiddleware:
    """Limita `/v1`. `/health` y `/ready` quedan fuera."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        per_minute: int,
        clock: Callable[[], float] = time.monotonic,
        max_clients: int = MAX_CLIENTS,
    ) -> None:
        self.app = app
        self.capacity = per_minute
        self.clock = clock
        self.max_clients = max_clients
        # ip -> (fichas, instante de la última petición)
        self.buckets: OrderedDict[str, tuple[float, float]] = OrderedDict()

    def _wait_seconds(self, client: str) -> int:
        """Gasta una ficha. Devuelve 0 si había, o los segundos hasta la siguiente."""
        now = self.clock()
        per_second = self.capacity / 60
        tokens, last = self.buckets.pop(client, (float(self.capacity), now))
        tokens = min(float(self.capacity), tokens + (now - last) * per_second)
        wait = 0 if tokens >= 1 else math.ceil((1 - tokens) / per_second)
        self.buckets[client] = (tokens - 1 if not wait else tokens, now)
        if len(self.buckets) > self.max_clients:
            self.buckets.popitem(last=False)
        return wait

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and self.capacity and scope["path"].startswith("/v1/"):
            client = scope.get("client")
            if wait := self._wait_seconds(client[0] if client else "-"):
                response = error_response(
                    429, ErrorCode.RATE_LIMITED, headers={"Retry-After": str(wait)}
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
