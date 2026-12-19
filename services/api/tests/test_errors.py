"""Errores: forma única, sin detalles internos ni eco de la entrada."""

from collections.abc import Callable, Iterator

import pytest
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

ORIGIN = "https://web.example.com"
INTERNAL_DETAIL = "postgresql://srl:clave-secreta@db/srl"


@pytest.fixture(autouse=True)
def extra_routes(app: FastAPI) -> None:
    """Rutas de prueba que fallan de distintas formas."""
    router = APIRouter(prefix="/test")

    @router.get("/boom/{item_id}")
    def boom(item_id: str) -> None:
        raise RuntimeError(INTERNAL_DETAIL)

    @router.get("/typed")
    def typed(number: int) -> int:
        return number

    @router.get("/forbidden")
    def forbidden() -> None:
        raise HTTPException(status_code=403, detail=INTERNAL_DETAIL)

    app.include_router(router)


def test_unhandled_error_is_generic_and_keeps_headers(
    client: TestClient, read_logs: Callable[[], list[dict[str, object]]]
) -> None:
    response = client.get("/test/boom/NombreReal", headers={"Origin": ORIGIN})
    request_id = response.headers["X-Request-ID"]
    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "internal_server_error",
            "message": "Internal Server Error",
            "request_id": request_id,
        }
    }
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["access-control-allow-origin"] == ORIGIN

    error, access = read_logs()
    assert error["error_type"] == "RuntimeError"
    assert error["traceback"]
    assert error["request_id"] == access["request_id"] == request_id
    assert access["route"] == "/test/boom/{item_id}"
    assert access["status"] == 500
    assert "clave-secreta" not in str([error, access])
    assert "NombreReal" not in str([error, access])


def test_validation_error_does_not_echo_input(client: TestClient) -> None:
    response = client.get("/test/typed?number=<script>")
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["fields"] == [{"loc": "query.number", "type": "int_parsing"}]
    assert "script" not in response.text


def test_http_exception_detail_is_not_exposed(client: TestClient) -> None:
    response = client.get("/test/forbidden")
    assert response.status_code == 403
    assert response.json()["error"]["message"] == "Forbidden"
    assert "clave-secreta" not in response.text


def test_not_found_and_method_not_allowed(client: TestClient) -> None:
    missing = client.get("/no-existe")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"

    wrong_method = client.post("/health")
    assert wrong_method.status_code == 405
    assert wrong_method.json()["error"]["code"] == "method_not_allowed"
    assert wrong_method.headers["Allow"] == "GET"


def test_openapi_uses_one_error_model(app: FastAPI) -> None:
    schemas = app.openapi()["components"]["schemas"]
    assert "ErrorResponse" in schemas
    assert "HTTPValidationError" not in schemas


def test_failure_after_response_started_is_reraised(
    app: FastAPI, client: TestClient, read_logs: Callable[[], list[dict[str, object]]]
) -> None:
    def broken_stream() -> Iterator[bytes]:
        yield b"parte"
        raise RuntimeError(INTERNAL_DETAIL)

    app.add_api_route("/test/stream", lambda: StreamingResponse(broken_stream()))

    with pytest.raises(RuntimeError):
        client.get("/test/stream")

    error, access = read_logs()
    assert error["error_type"] == "RuntimeError"
    assert access["status"] == 200
    assert "clave-secreta" not in str([error, access])
