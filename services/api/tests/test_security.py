"""CORS, hosts permitidos y documentación según el entorno."""

from fastapi.testclient import TestClient
from srl_api.config import Settings
from srl_api.main import create_app

ORIGIN = "https://web.example.com"
PREFLIGHT = {"Access-Control-Request-Method": "GET"}


def test_cors_allows_only_configured_origin(client: TestClient) -> None:
    allowed = client.get("/health", headers={"Origin": ORIGIN})
    assert allowed.headers["access-control-allow-origin"] == ORIGIN
    assert allowed.headers["access-control-expose-headers"] == "X-Request-ID, Retry-After"
    assert "access-control-allow-credentials" not in allowed.headers

    other = client.get("/health", headers={"Origin": "https://evil.example.com"})
    assert "access-control-allow-origin" not in other.headers


def test_cors_preflight(client: TestClient) -> None:
    ok = client.options("/health", headers={"Origin": ORIGIN, **PREFLIGHT})
    assert ok.status_code == 200
    assert ok.headers["X-Frame-Options"] == "DENY"

    post = client.options(
        "/health", headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST"}
    )
    assert post.status_code == 400


def test_unknown_host_is_rejected_with_headers(client: TestClient) -> None:
    response = client.get("/health", headers={"Host": "evil.example.com"})
    assert response.status_code == 400
    assert response.headers["X-Frame-Options"] == "DENY"


def test_docs_are_disabled_in_production(client: TestClient) -> None:
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_docs_are_available_in_local() -> None:
    client = TestClient(create_app(Settings(environment="local")), base_url="http://localhost")
    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "Content-Security-Policy" not in docs.headers
    assert "Strict-Transport-Security" not in docs.headers
    assert client.get("/openapi.json").status_code == 200
    assert "Content-Security-Policy" in client.get("/health").headers
