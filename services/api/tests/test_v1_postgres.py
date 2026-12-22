"""De archivo publicado a respuesta HTTP, con PostgreSQL real."""

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, func, select
from srl_api import loader
from srl_api.config import Settings
from srl_api.db import models
from srl_api.main import create_app
from srl_schemas.api import ChampionDetail, ChampionList, Curve, Meta, SpikeList

Publish = Callable[..., Path]
CURVE = "/v1/champions/1/curves?metric=cs&role=MIDDLE"
SPIKES = "/v1/champions/1/spikes?role=MIDDLE"


@pytest.fixture
def client(database_url: str, writer: Engine) -> Iterator[TestClient]:
    app = create_app(Settings(database_url=SecretStr(database_url)))
    with TestClient(app, base_url="http://localhost") as client:
        yield client


def test_empty_database_is_not_ready(client: TestClient) -> None:
    for path in ("/v1/meta", "/v1/champions", "/v1/champions?patch=16.24", CURVE):
        response = client.get(path)
        assert (response.status_code, response.json()["code"]) == (503, "not_ready")


def test_loaded_publication_is_served_as_is(
    client: TestClient, database_url: str, publish: Publish
) -> None:
    folder = publish()
    release = loader.load_release(folder, database_url)

    meta = Meta.model_validate(client.get("/v1/meta").json())
    assert meta.latest_patch == "16.24"
    assert meta.releases == [release]

    champions = ChampionList.model_validate(client.get("/v1/champions").json())
    assert [champion.name for champion in champions.champions] == ["Ahri", "Zed"]

    for path, model, file_name in (
        ("/v1/champions/1", ChampionDetail, "champions.jsonl"),
        (CURVE, Curve, "curves.jsonl"),
        (SPIKES, SpikeList, "spikes.jsonl"),
    ):
        published = (folder / file_name).read_text(encoding="utf-8").splitlines()[0]
        response = client.get(path)
        assert response.status_code == 200
        assert model.model_validate(response.json()) == model.model_validate_json(published)


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("/v1/champions?patch=16.23", "patch_not_found"),
        ("/v1/champions/999", "champion_not_found"),
        ("/v1/champions/999/curves?metric=cs&role=MIDDLE", "champion_not_found"),
        ("/v1/champions/999/spikes?role=MIDDLE", "champion_not_found"),
        ("/v1/champions/1/curves?metric=gold&role=MIDDLE", "segment_not_available"),
        (f"{CURVE}&tier=diamond", "segment_not_available"),
        (f"{SPIKES}&platform=la1", "segment_not_available"),
    ],
)
def test_missing_data_has_its_own_code(
    client: TestClient, database_url: str, publish: Publish, path: str, code: str
) -> None:
    loader.load_release(publish(), database_url)
    response = client.get(path)
    assert (response.status_code, response.json()["code"]) == (404, code)
    assert response.headers["Cache-Control"] == "no-store"
    assert "ETag" not in response.headers


def test_cache_headers_and_304(client: TestClient, database_url: str, publish: Publish) -> None:
    loader.load_release(publish(), database_url)
    latest = client.get(CURVE)
    explicit = client.get(f"{CURVE}&patch=16.24")
    assert latest.headers["Cache-Control"] == "public, max-age=300"
    assert explicit.headers["Cache-Control"] == "public, max-age=86400"
    assert client.get("/v1/meta").headers["Cache-Control"] == "public, max-age=300"
    etag = latest.headers["ETag"]
    assert etag == explicit.headers["ETag"] == 'W/"0.1.0-1624-20261219t1030"'

    meta_etag = client.get("/v1/meta").headers["ETag"]
    assert meta_etag != etag  # meta depende de todas las cargas, no de una publicación
    for path in ("/v1/meta", "/v1/champions", "/v1/champions/1", CURVE, SPIKES):
        own = meta_etag if path == "/v1/meta" else etag
        cached = client.get(path, headers={"If-None-Match": f'"otro", {own}'})
        assert (cached.status_code, cached.content) == (304, b"")
        assert cached.headers["ETag"] == own
        assert client.get(path, headers={"If-None-Match": '"otro"'}).status_code == 200

        head = client.head(path)
        assert head.status_code == 200
        assert head.headers["ETag"] == own


def test_new_publication_replaces_the_patch(
    client: TestClient, database_url: str, writer: Engine, publish: Publish
) -> None:
    loader.load_release(publish(), database_url)
    old_etag = client.get("/v1/champions").headers["ETag"]
    loader.load_release(publish(release_id="1624-20261220t0900", names=("Lux",)), database_url)

    response = client.get("/v1/champions", headers={"If-None-Match": old_etag})
    assert response.status_code == 200
    assert [champion["name"] for champion in response.json()["champions"]] == ["Lux"]
    with writer.connect() as connection:
        for table in (models.Champion, models.Curve, models.Spike):
            assert connection.scalar(select(func.count()).select_from(table)) == 1


def test_latest_patch_is_compared_as_number(
    client: TestClient, database_url: str, publish: Publish
) -> None:
    loader.load_release(publish("16.10", "1610-aaaaaaaa", ("Lux",)), database_url)
    loader.load_release(publish("16.9", "1609-bbbbbbbb", ("Zed",)), database_url)
    meta = client.get("/v1/meta").json()
    assert [release["patch"] for release in meta["releases"]] == ["16.10", "16.9"]
    assert client.get("/v1/champions").json()["patch"] == "16.10"
    assert client.get("/v1/champions?patch=16.9").json()["patch"] == "16.9"


def test_rejected_publication_changes_nothing(
    client: TestClient, database_url: str, publish: Publish
) -> None:
    loader.load_release(publish(), database_url)
    broken = publish(release_id="1624-20261220t0900", names=("Lux",))
    with (broken / "spikes.jsonl").open("a", encoding="utf-8") as file:
        file.write("{}\n")
    with pytest.raises(loader.LoadError):
        loader.load_release(broken, database_url)
    assert client.get("/v1/meta").json()["releases"][0]["release_id"] == "1624-20261219t1030"


def test_command_loads_with_the_writer_url(
    database_url: str,
    writer: Engine,
    publish: Publish,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv(loader.WRITER_VARIABLE, database_url)
    loader.main([str(publish())])
    assert "Cargado el parche 16.24" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("patch", "release_id"),
    [
        ("16.23", "1623-20261210t0900"),  # otro parche, generado antes que el vigente
        ("16.24", "1624-20261210t0900"),  # volver a una publicación anterior del mismo
        ("16.24", "1624-20261219t1030"),  # recargar la misma
    ],
)
def test_meta_etag_changes_with_every_load(
    client: TestClient, database_url: str, publish: Publish, patch: str, release_id: str
) -> None:
    loader.load_release(publish(), database_url)
    before = client.get("/v1/meta").headers["ETag"]
    assert client.get("/v1/meta").headers["ETag"] == before  # estable sin cargas

    older = "2026-12-10T09:00:00Z"
    loader.load_release(publish(patch, release_id, ("Lux",), older), database_url)

    response = client.get("/v1/meta", headers={"If-None-Match": before})
    assert response.status_code == 200
    assert response.headers["ETag"] != before
