"""Tests de /health."""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from srl_api.config import Settings
from srl_api.main import app as default_app
from srl_api.main import create_app


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["Cache-Control"] == "no-store"


def test_security_headers(client: TestClient) -> None:
    headers = client.get("/health").headers
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Referrer-Policy"] == "no-referrer"
    assert headers["Cross-Origin-Resource-Policy"] == "same-site"
    assert headers["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert headers["Strict-Transport-Security"].startswith("max-age=")


def test_request_id_is_new_and_not_taken_from_client(client: TestClient) -> None:
    first = client.get("/health", headers={"X-Request-ID": "inventado"})
    second = client.get("/health")
    assert first.headers["X-Request-ID"] != "inventado"
    assert first.headers["X-Request-ID"] != second.headers["X-Request-ID"]


def test_access_log_has_request_id_and_no_query_string(
    client: TestClient, read_logs: Callable[[], list[dict[str, object]]]
) -> None:
    response = client.get(
        "/health?summoner=NombreReal", headers={"Authorization": "Bearer secreto"}
    )
    [entry] = read_logs()
    assert entry["request_id"] == response.headers["X-Request-ID"]
    assert entry["method"] == "GET"
    assert entry["route"] == "/health"
    assert entry["status"] == 200
    assert isinstance(entry["duration_ms"], float)
    assert "NombreReal" not in str(entry)
    assert "secreto" not in str(entry)


def test_module_app_exposes_health() -> None:
    """La app que arranca uvicorn (ajustes del entorno) tiene la ruta."""
    assert "/health" in default_app.openapi()["paths"]


def test_production_refuses_to_start_without_database() -> None:
    app = create_app(Settings())
    with pytest.raises(RuntimeError, match="DATABASE_URL"), TestClient(app):
        pass


def test_local_starts_without_database() -> None:
    app = create_app(Settings(environment="local"))
    with TestClient(app, base_url="http://localhost") as client:
        assert client.get("/health").status_code == 200
