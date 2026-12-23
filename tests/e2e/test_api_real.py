"""La API real sirve exactamente lo que `publish` escribió. Se lanza con `tests/e2e/run.py`.

Sin las variables `SRL_E2E_*` (suite normal) se salta.
"""

import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import psycopg
import pytest

pytestmark = pytest.mark.skipif(
    "SRL_E2E_API_URL" not in os.environ, reason="e2e: se lanza con tests/e2e/run.py"
)

PATCH = "16.24"
PRIVATE = ("puuid", "match_id", "matchId", "player_key")


def _lines(name: str) -> list[dict[str, Any]]:
    path = Path(os.environ["SRL_E2E_PUBLISHED"]) / name
    return [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line]


@pytest.fixture(scope="module")
def api() -> Iterator[httpx.Client]:
    with httpx.Client(base_url=os.environ["SRL_E2E_API_URL"], timeout=30) as client:
        yield client


def _get(api: httpx.Client, path: str, **params: str) -> Any:
    response = api.get(path, params=params)
    assert response.status_code == 200, f"{path} {params}: {response.status_code}"
    for word in PRIVATE:
        assert word not in response.text, f"{path}: {word}"
    return response.json()


def _segment_params(segment: dict[str, str]) -> dict[str, str]:
    return {name: segment[name] for name in ("role", "tier", "platform", "patch")}


def _key(champion_id: int, segment: dict[str, str]) -> tuple[Any, ...]:
    return (champion_id, *_segment_params(segment).values())


def test_meta_announces_the_loaded_publication(api: httpx.Client) -> None:
    (release,) = _lines("release.json")
    meta = _get(api, "/v1/meta")

    assert meta["latest_patch"] == PATCH
    (served,) = meta["releases"]
    assert served["release_id"] == release["release_id"]
    assert served["release_id"].endswith("-synthetic")
    assert served["games"] == release["games"] == 800  # 2400 partidas en tres parches
    assert meta["min_games"] == 100
    assert meta["min_players"] == 30


def test_champions_are_served_as_published(api: httpx.Client) -> None:
    published = _lines("champions.jsonl")
    listed = _get(api, "/v1/champions", patch=PATCH)

    assert len(published) == 25
    assert listed["champions"] == sorted(
        (detail["champion"] for detail in published), key=lambda c: c["name"].casefold()
    )
    assert _get(api, "/v1/champions") == listed  # sin `patch`, el más reciente
    for detail in published:
        champion_id = detail["champion"]["champion_id"]
        assert _get(api, f"/v1/champions/{champion_id}", patch=PATCH) == detail


def test_every_offered_segment_has_its_curves_and_spikes(api: httpx.Client) -> None:
    curves = {
        (*_key(c["champion_id"], c["segment"]), c["metric"]): c for c in _lines("curves.jsonl")
    }
    spikes = {_key(s["champion_id"], s["segment"]): s for s in _lines("spikes.jsonl")}
    served_curves = served_spikes = 0

    for detail in _lines("champions.jsonl"):
        champion_id = detail["champion"]["champion_id"]
        for info in detail["segments"]:
            params = _segment_params(info["segment"])
            key = _key(champion_id, info["segment"])
            for metric in ("gold", "cs", "xp", "damage"):
                path = f"/v1/champions/{champion_id}/curves"
                curve = _get(api, path, metric=metric, **params)
                assert curve == curves[(*key, metric)]
                assert curve["sample"] == info["sample"]
                served_curves += 1
            assert _get(api, f"/v1/champions/{champion_id}/spikes", **params) == spikes[key]
            served_spikes += 1

    # No sobra ningún documento que la ficha no ofrezca
    assert (served_curves, served_spikes) == (len(curves), len(spikes))
    assert sum(len(item["spikes"]) for item in spikes.values()) > 0


@pytest.mark.parametrize(
    ("path", "params", "status", "code"),
    [
        ("/v1/champions/999", {}, 404, "champion_not_found"),
        ("/v1/champions", {"patch": "15.1"}, 404, "patch_not_found"),
        (
            "/v1/champions/1/curves",
            {"metric": "gold", "role": "UTILITY"},
            404,
            "segment_not_available",
        ),
        ("/v1/champions", {"x": "1"}, 422, "invalid_request"),
        ("/v1/champions/1/curves", {"metric": "mmr", "role": "TOP"}, 422, "invalid_request"),
    ],
)
def test_errors_keep_the_contract(
    api: httpx.Client, path: str, params: dict[str, str], status: int, code: str
) -> None:
    response = api.get(path, params=params)

    assert (response.status_code, response.json()["code"]) == (status, code)
    assert set(response.json()) == {"code", "message", "request_id"}


def test_cache_answers_304_for_the_same_release(api: httpx.Client) -> None:
    first = api.get("/v1/champions", params={"patch": PATCH})
    again = api.get(
        "/v1/champions", params={"patch": PATCH}, headers={"If-None-Match": first.headers["etag"]}
    )

    assert (again.status_code, again.content) == (304, b"")


@pytest.mark.parametrize(
    "statement",
    [
        "DELETE FROM releases",
        "UPDATE champions SET doc = '{}'",
        "DROP TABLE spikes",
        "CREATE TABLE intruso (a int)",
    ],
)
def test_the_api_user_cannot_write(statement: str) -> None:
    with psycopg.connect(os.environ["SRL_E2E_READER_URL"], autocommit=True) as connection:
        # Aunque pida escribir: lo impiden los permisos, no la opción de la sesión.
        connection.execute("SET default_transaction_read_only = off")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            connection.execute(statement)  # type: ignore[arg-type]
