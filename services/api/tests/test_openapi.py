"""El contrato en Git coincide con el código."""

import json

from srl_api import openapi


def test_committed_openapi_is_up_to_date() -> None:
    assert openapi.OUTPUT.read_text(encoding="utf-8") == openapi.render(), (
        "Regenera con: uv run python -m srl_api.openapi"
    )


def test_operations_and_errors_follow_the_contract() -> None:
    schema = json.loads(openapi.render())
    operations = {
        path: set(methods) for path, methods in schema["paths"].items() if path.startswith("/v1")
    }
    assert operations == {
        "/v1/meta": {"get"},
        "/v1/champions": {"get"},
        "/v1/champions/{champion_id}": {"get"},
        "/v1/champions/{champion_id}/curves": {"get"},
        "/v1/champions/{champion_id}/spikes": {"get"},
    }
    ids = {schema["paths"][path]["get"]["operationId"] for path in operations}
    assert ids == {"get_meta", "list_champions", "get_champion", "get_curve", "get_spikes"}
    assert "ApiError" in schema["components"]["schemas"]
    assert "HTTPValidationError" not in schema["components"]["schemas"]
