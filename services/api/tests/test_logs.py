"""Configuración de logging."""

import logging

from srl_api.logs import JsonFormatter, configure_logging


def test_configure_logging_is_idempotent_and_mutes_uvicorn_access() -> None:
    configure_logging("INFO")
    configure_logging("INFO")
    for name in ("srl_api", "uvicorn"):
        [handler] = logging.getLogger(name).handlers
        assert isinstance(handler.formatter, JsonFormatter)
    assert logging.getLogger("uvicorn.access").disabled
