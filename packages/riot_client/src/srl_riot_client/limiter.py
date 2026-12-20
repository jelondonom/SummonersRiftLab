"""Rate limiter de registro deslizante (ADR 0002 §5).

Se guarda el instante de cada llamada. Así ningún límite se supera en ninguna ventana,
cosa que un token bucket no garantiza.
"""

import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable, Mapping

_APP_HEADER = "x-app-rate-limit"
_METHOD_HEADER = "x-method-rate-limit"

# (host, None) es el ámbito de app; (host, método) es el ámbito de método
_Scope = tuple[str, str | None]


def _parse_limits(header: str | None) -> dict[int, int]:
    """`"20:1,100:120"` (llamadas:segundos) -> `{1: 20, 120: 100}`. Ignora trozos mal formados."""
    limits: dict[int, int] = {}
    for part in (header or "").split(","):
        calls, _, seconds = part.strip().partition(":")
        if calls.isdecimal() and seconds.isdecimal() and int(calls) > 0 and int(seconds) > 0:
            limits[int(seconds)] = int(calls)
    return limits


class RateLimiter:
    """Registro deslizante por ámbito. Reloj y espera inyectables para los tests.

    El estado vive en memoria y en un solo event loop: un solo proceso por key.
    """

    def __init__(
        self,
        app_limits: Mapping[int, int],  # {segundos: llamadas}, p. ej. {1: 20, 120: 100}
        *,
        margin: float = 0.25,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if any(seconds <= 0 or calls <= 0 for seconds, calls in app_limits.items()):
            raise ValueError("Los límites deben ser positivos")
        self._app_limits = dict(app_limits)
        self._margin = margin
        self._clock = clock
        self._sleep = sleep
        self._limits: dict[_Scope, dict[int, int]] = {}  # solo lo aprendido de las cabeceras
        self._calls: dict[_Scope, deque[float]] = {}
        self._blocked_until: dict[_Scope, float] = {}

    async def acquire(self, host: str, method: str) -> None:
        """Espera hasta que la app y el método tengan cupo, y lo consume."""
        scopes: tuple[_Scope, _Scope] = ((host, None), (host, method))
        while True:
            now = self._clock()
            wait = max(self._wait_time(scope, now) for scope in scopes)
            if wait <= 0:
                break
            await self._sleep(wait)
        # Sin await entre comprobar y anotar: en un solo event loop no hace falta lock
        for scope in scopes:
            self._calls.setdefault(scope, deque()).append(now)

    def update_limits(self, host: str, method: str, headers: Mapping[str, str]) -> None:
        """Ajusta las ventanas con X-App-Rate-Limit y X-Method-Rate-Limit."""
        lowered = {name.lower(): value for name, value in headers.items()}
        for scope, header in (((host, None), _APP_HEADER), ((host, method), _METHOD_HEADER)):
            limits = _parse_limits(lowered.get(header))
            if limits:  # las cabeceras mandan sobre la configuración
                self._limits[scope] = limits

    def block(self, host: str, method: str | None, seconds: float) -> None:
        """Pausa un método, o el host entero si method es None."""
        scope = (host, method)
        until = self._clock() + seconds
        self._blocked_until[scope] = max(until, self._blocked_until.get(scope, until))

    async def pause(self, seconds: float) -> None:
        """Espera sin consumir cupo (backoff). Comparte la espera inyectada."""
        await self._sleep(seconds)

    def _limits_for(self, scope: _Scope) -> dict[int, int]:
        # El límite de método se desconoce hasta la primera respuesta
        default = self._app_limits if scope[1] is None else {}
        return self._limits.get(scope, default)

    def _wait_time(self, scope: _Scope, now: float) -> float:
        """Segundos que faltan para que `scope` admita una llamada más (0 o menos: ya)."""
        wait = self._blocked_until.get(scope, now) - now
        calls = self._calls.get(scope)
        if not calls:
            return wait
        limits = self._limits_for(scope)
        # Olvida lo que ya no cabe en ninguna ventana. Un método sin límite conocido
        # conserva lo de las ventanas de app, por si las cabeceras llegan después.
        longest = max(limits or self._limits_for((scope[0], None)), default=0)
        while calls and now - calls[0] > longest + self._margin:
            calls.popleft()
        for seconds, allowed in limits.items():
            if len(calls) >= allowed:
                wait = max(wait, calls[-allowed] + seconds + self._margin - now)
        return wait
