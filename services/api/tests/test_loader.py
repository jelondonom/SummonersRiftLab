"""Cargador: validación de archivos, sin base de datos."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from srl_api import loader

Publish = Callable[..., Path]


def _change(folder: Path, name: str, change: Callable[[dict[str, Any]], None]) -> None:
    """Modifica el primer documento de un archivo."""
    path = folder / name
    first, *rest = path.read_text(encoding="utf-8").splitlines()
    document = json.loads(first)
    change(document)
    path.write_text("\n".join([json.dumps(document), *rest]) + "\n", encoding="utf-8")


def test_reads_a_valid_publication(publish: Publish) -> None:
    publication = loader.read_publication(publish())
    assert publication.patch_id == 1624
    assert publication.release.release_id == "1624-20261219t1030"
    assert [len(publication.champions), len(publication.curves), len(publication.spikes)] == [2] * 3
    assert publication.curves[0]["games"] == 120
    assert publication.curves[0]["metric"] == "cs"


@pytest.mark.parametrize(
    "name", ["release.json", "champions.jsonl", "curves.jsonl", "spikes.jsonl"]
)
def test_every_file_is_required(publish: Publish, name: str) -> None:
    folder = publish()
    (folder / name).unlink()
    with pytest.raises(loader.LoadError, match=name):
        loader.read_publication(folder)


@pytest.mark.parametrize(
    ("name", "change", "message"),
    [
        ("curves.jsonl", lambda d: d["sample"].update(games=99), "sample.games"),
        ("curves.jsonl", lambda d: d["sample"].update(players=29), "sample.players"),
        ("curves.jsonl", lambda d: d["points"][0].update(games=49), "points.0.games"),
        ("curves.jsonl", lambda d: d["points"][0].update(p50=float("nan")), "no finito"),
        ("curves.jsonl", lambda d: d.update(puuid="valor-privado"), "puuid: extra_forbidden"),
        ("curves.jsonl", lambda d: d.update(champion_id=99), "no está en champions"),
        ("curves.jsonl", lambda d: d["segment"].update(patch="16.23"), "parche distinto"),
        ("champions.jsonl", lambda d: d.update(patch="16.23"), "parche distinto"),
        ("release.json", lambda d: d.update(patch="16.05"), "canónica"),
        ("release.json", lambda d: d.update(release_id="MAYÚSCULAS"), "release_id"),
    ],
)
def test_rejects_what_breaks_the_contract(
    publish: Publish, name: str, change: Callable[[dict[str, Any]], None], message: str
) -> None:
    folder = publish()
    _change(folder, name, change)
    with pytest.raises(loader.LoadError, match=message) as error:
        loader.read_publication(folder)
    assert "valor-privado" not in str(error.value)


@pytest.mark.parametrize("name", ["champions.jsonl", "curves.jsonl", "spikes.jsonl"])
def test_rejects_repeated_keys(publish: Publish, name: str) -> None:
    folder = publish()
    path = folder / name
    first = path.read_text(encoding="utf-8").splitlines()[0]
    path.write_text(path.read_text(encoding="utf-8") + first + "\n", encoding="utf-8")
    with pytest.raises(loader.LoadError, match=f"{name}:3: clave repetida"):
        loader.read_publication(folder)


def test_rejects_an_empty_champion_list_and_broken_files(publish: Publish) -> None:
    folder = publish()
    (folder / "champions.jsonl").write_text("", encoding="utf-8")
    with pytest.raises(loader.LoadError, match="vacío"):
        loader.read_publication(folder)
    (folder / "champions.jsonl").write_bytes(b"\xff")
    with pytest.raises(loader.LoadError, match="no se puede leer"):
        loader.read_publication(folder)


def test_command_uses_only_the_writer_url(
    publish: Publish, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://srl_api:x@127.0.0.1:1/srl")
    monkeypatch.delenv(loader.WRITER_VARIABLE, raising=False)
    with pytest.raises(SystemExit, match=loader.WRITER_VARIABLE):
        loader.main([str(publish())])


def test_command_reports_rejection_and_database_errors_without_secrets(
    publish: Publish, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(
        loader.WRITER_VARIABLE, "postgresql+psycopg://srl:clave-falsa@127.0.0.1:1/srl"
    )
    with pytest.raises(SystemExit, match="rechazada"):
        loader.main([str(tmp_path)])
    with pytest.raises(SystemExit) as error:
        loader.main([str(publish())])
    assert str(error.value) == "Error de base de datos: OperationalError"


@pytest.mark.parametrize("name", ["curves.jsonl", "spikes.jsonl"])
@pytest.mark.parametrize(
    ("field", "value"), [("tier", "diamond"), ("platform", "la1"), ("role", "TOP")]
)
def test_rejects_segments_that_the_champion_does_not_list(
    publish: Publish, name: str, field: str, value: str
) -> None:
    folder = publish()
    _change(folder, name, lambda document: document["segment"].update({field: value}))
    with pytest.raises(loader.LoadError, match=f"{name}:1: segmento que no está"):
        loader.read_publication(folder)


def test_a_listed_segment_may_have_no_curves(publish: Publish) -> None:
    folder = publish()
    (folder / "curves.jsonl").write_text("", encoding="utf-8")
    assert loader.read_publication(folder).curves == []


@pytest.mark.parametrize("environment", [None, "production", "LOCAL", ""])
def test_synthetic_data_needs_the_local_environment(
    publish: Publish, monkeypatch: pytest.MonkeyPatch, environment: str | None
) -> None:
    if environment is None:
        monkeypatch.delenv("SRL_API_ENV", raising=False)
    else:
        monkeypatch.setenv("SRL_API_ENV", environment)
    folder = publish(release_id="1624-20261219t1030-synthetic")
    with pytest.raises(loader.LoadError, match="SRL_API_ENV=local"):
        loader.read_publication(folder)


def test_synthetic_data_loads_in_local(publish: Publish, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SRL_API_ENV", "local")
    folder = publish(release_id="1624-20261219t1030-synthetic")
    assert loader.read_publication(folder).release.release_id.endswith("-synthetic")
