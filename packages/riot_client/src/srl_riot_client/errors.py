"""Errores del cliente (ADR 0002 §4).

El mensaje lleva método y estado. Nunca la key, cabeceras, URL, PUUID ni nombre.
"""


class RiotError(Exception):
    """Base de todos los errores de Riot."""

    def __init__(self, method: str, status: int | None = None) -> None:
        super().__init__(f"{method}: {status if status is not None else 'sin respuesta'}")
        self.method = method  # p. ej. "match-v5.match"
        self.status = status


class RiotAuthError(RiotError):
    """401 o 403: key ausente, vencida o bloqueada, o ruta incorrecta."""


class RiotNotFoundError(RiotError):
    """404."""


class RiotRequestError(RiotError):
    """Otra respuesta no reintentable (4xx, 3xx): la petición está mal hecha."""


class RiotRateLimitError(RiotError):
    """429 tras agotar los reintentos."""


class RiotUnavailableError(RiotError):
    """Fallo temporal: red caída o cuerpo ilegible."""


class RiotServerError(RiotUnavailableError):
    """5xx."""


class RiotTimeoutError(RiotUnavailableError):
    """Sin respuesta a tiempo."""
