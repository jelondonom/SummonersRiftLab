"""`/v1` sin PostgreSQL: validación de entrada, base caída y límite de peticiones."""

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from srl_api.config import Settings
from srl_api.main import create_app
from srl_api.ratelimit import RateLimitMiddleware

WEB = "https://web.example.com"
# Puerto 1: nadie escucha. Las validaciones deben fallar antes de tocar la base.
UNREACHABLE = SecretStr("postgresql+psycopg://usuario:clave-falsa@127.0.0.1:1/srl")
CURVES = "/v1/champions/1/curves?metric=cs&role=MIDDLE"


def _client(**settings: object) -> TestClient:
    app = create_app(Settings.model_validate({"database_url": UNREACHABLE, **settings}))
    return TestClient(app, base_url="http://localhost")


@pytest.mark.parametrize(
    "path",
    [
        "/v1/meta?x=1",
        "/v1/champions?patch=16.24&x=1",
        "/v1/champions?patch=16.24&patch=16.23",  # repetido: otra forma de saltar la caché
        "/v1/champions?patch=16",
        "/v1/champions?patch=16.245",
        "/v1/champions?patch=%D9%A1%D9%A6.24",  # dígitos árabes: no son un parche
        "/v1/champions/0",
        "/v1/champions/99999999999",
        "/v1/champions/abc",
        "/v1/champions/1/curves?role=MIDDLE",  # falta metric
        "/v1/champions/1/curves?metric=cs",  # falta role
        "/v1/champions/1/curves?metric=kills&role=MIDDLE",
        f"{CURVES}&tier=iron",
        f"{CURVES}&platform=euw1",
        "/v1/champions/1/spikes",
        "/v1/champions/1/spikes?role=MIDDLE&metric=cs",
    ],
)
def test_invalid_requests_are_rejected_before_the_database(path: str) -> None:
    response = _client().get(path)
    assert response.status_code == 422, response.text
    assert response.json()["code"] == "invalid_request"
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize(
    "path",
    [
        "/v1/meta",
        "/v1/champions",
        "/v1/champions/1",
        CURVES,
        "/v1/champions/1/spikes?role=MIDDLE",
    ],
)
def test_database_down_is_not_ready(path: str) -> None:
    response = _client().get(path)
    assert response.status_code == 503
    assert response.json()["code"] == "not_ready"
    for leak in ("clave-falsa", "usuario", "127.0.0.1"):
        assert leak not in response.text


def test_without_database_url_is_not_ready(client: TestClient) -> None:
    response = client.get("/v1/meta")
    assert response.status_code == 503
    assert response.json()["code"] == "not_ready"


def test_rate_limit_applies_only_to_v1() -> None:
    client = _client(rate_limit_per_minute=2, cors_origins=(WEB,))
    for _ in range(2):
        assert client.get("/v1/meta?x=1").status_code == 422
    response = client.get("/v1/meta?x=1", headers={"Origin": WEB})
    assert response.status_code == 429
    assert response.json()["code"] == "rate_limited"
    assert 1 <= int(response.headers["Retry-After"]) <= 30
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["access-control-allow-origin"] == WEB
    assert "Retry-After" in response.headers["access-control-expose-headers"]
    assert client.get("/health").status_code == 200


def test_rate_limit_can_be_turned_off() -> None:
    client = _client(rate_limit_per_minute=0)
    assert {client.get("/v1/meta?x=1").status_code for _ in range(200)} == {422}


def test_bucket_refills_with_time_and_forgets_the_oldest_client() -> None:
    now = [0.0]
    limiter = RateLimitMiddleware(
        app=None,  # type: ignore[arg-type]  # solo se prueba el cubo
        per_minute=60,
        clock=lambda: now[0],
        max_clients=2,
    )
    assert [limiter._wait_seconds("a") for _ in range(60)] == [0] * 60
    assert limiter._wait_seconds("a") == 1
    now[0] = 1.0  # se repone una ficha por segundo
    assert limiter._wait_seconds("a") == 0
    limiter._wait_seconds("b")
    limiter._wait_seconds("c")
    assert list(limiter.buckets) == ["b", "c"]


def test_rate_limit_setting_comes_from_the_environment() -> None:
    assert Settings.from_env({}).rate_limit_per_minute == 120
    assert Settings.from_env({"SRL_API_RATE_LIMIT": "0"}).rate_limit_per_minute == 0
    with pytest.raises(ValueError):
        Settings.from_env({"SRL_API_RATE_LIMIT": "-1"})
