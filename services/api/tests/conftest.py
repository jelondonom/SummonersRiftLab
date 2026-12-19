"""Fixtures comunes: app con ajustes explícitos y captura de logs."""

import io
import json
import logging
from collections.abc import Callable, Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from srl_api.config import Settings
from srl_api.logs import JsonFormatter
from srl_api.main import create_app

WEB = "https://web.example.com"


@pytest.fixture
def app() -> FastAPI:
    """App de producción, independiente de las variables de entorno de la máquina."""
    return create_app(Settings(cors_origins=(WEB,)))


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app, base_url="http://localhost")


@pytest.fixture
def read_logs(app: FastAPI) -> Iterator[Callable[[], list[dict[str, object]]]]:
    """Devuelve las líneas JSON emitidas por `srl_api` durante el test."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("srl_api")
    logger.addHandler(handler)
    yield lambda: [json.loads(line) for line in stream.getvalue().splitlines()]
    logger.removeHandler(handler)
