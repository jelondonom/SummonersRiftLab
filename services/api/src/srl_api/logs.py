"""Logs estructurados (una línea JSON por evento) con request id.

Regla: sin PII ni secretos. No se registran IP, cabeceras, query string ni la ruta literal,
y de las excepciones solo salen el tipo y la pila, nunca el mensaje (puede llevar SQL,
cadenas de conexión o datos de entrada).
"""

import json
import logging
import sys
import traceback
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

# Únicos campos `extra` que llegan al log: lista blanca.
_EXTRA_FIELDS = ("method", "route", "status", "duration_ms")


class JsonFormatter(logging.Formatter):
    """Serializa cada registro como un objeto JSON."""

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "request_id": request_id_var.get(),
        }
        entry.update({k: record.__dict__[k] for k in _EXTRA_FIELDS if k in record.__dict__})
        if record.exc_info and (exc := record.exc_info[1]) is not None:
            entry["error_type"] = type(exc).__name__
            # Solo carpeta/archivo: la ruta completa delata el usuario de la máquina.
            entry["traceback"] = [
                f"{'/'.join(Path(frame.filename).parts[-2:])}:{frame.lineno} {frame.name}"
                for frame in traceback.extract_tb(exc.__traceback__)
            ]
        return json.dumps(entry, ensure_ascii=False)


def configure_logging(level: str) -> None:
    """Aplica el formato JSON a la API y a uvicorn. Se puede llamar varias veces."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    for name in ("srl_api", "uvicorn"):
        logger = logging.getLogger(name)
        logger.handlers = [handler]
        logger.setLevel(level)
        logger.propagate = False
    # El log de acceso de uvicorn escribe IP y query string: lo sustituye el nuestro.
    logging.getLogger("uvicorn.access").disabled = True
