"""/ready sin PostgreSQL y validación de `DATABASE_URL`."""

import json

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from srl_api.config import Settings
from srl_api.main import create_app

# Puerto 1: nadie escucha, la conexión falla al momento.
UNREACHABLE = "postgresql+psycopg://usuario:clave-falsa@127.0.0.1:1/srl"


def test_ready_without_database(client: TestClient) -> None:
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "not_ready"
    assert response.headers["Cache-Control"] == "no-store"


def test_ready_with_unreachable_database(capsys: pytest.CaptureFixture[str]) -> None:
    app = create_app(Settings(database_url=SecretStr(UNREACHABLE)))
    with TestClient(app, base_url="http://localhost") as client:
        response = client.get("/ready")
        assert client.get("/health").status_code == 200  # el proceso sigue vivo

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "not_ready"
    logs = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert logs[0]["msg"] == "database_unavailable: OperationalError"
    for leak in ("clave-falsa", "usuario", "127.0.0.1"):
        assert leak not in str(logs)
        assert leak not in response.text


def test_database_url_is_read_and_kept_secret() -> None:
    settings = Settings.from_env({"DATABASE_URL": UNREACHABLE})
    assert settings.database_url is not None
    assert settings.database_url.get_secret_value() == UNREACHABLE
    assert "clave-falsa" not in repr(settings)


def test_wrong_driver_is_rejected_without_echoing_the_url() -> None:
    with pytest.raises(ValidationError) as error:
        Settings.from_env({"DATABASE_URL": "postgresql://usuario:clave-falsa@db/srl"})
    assert "clave-falsa" not in str(error.value)
