"""Dónde escribe el productor y dónde busca el consumidor (CT-10, CT-11)."""

from pathlib import Path

import pytest
from srl_schemas.platform import Platform
from srl_schemas.raw import RawKind, raw_path


@pytest.mark.parametrize("platform", list(Platform))
@pytest.mark.parametrize("kind", list(RawKind))
def test_layout(kind: RawKind, platform: Platform, tmp_path: Path) -> None:  # CT-10
    path = raw_path(tmp_path, kind, platform, "LA1_1")

    assert path == tmp_path / kind.value / platform.value / "LA1_1.json.gz"


@pytest.mark.parametrize(  # ejemplos del árbol del ADR 0002 §3
    "key",
    [
        "LA2_1234567890",
        "2026-12-18_RANKED_SOLO_5x5_EMERALD_II_p0001",
        "2026-12-18_RANKED_FLEX_SR_MASTER",
    ],
)
def test_keys_of_the_contract_are_accepted(key: str, tmp_path: Path) -> None:  # CT-10
    assert raw_path(tmp_path, RawKind.MATCH, Platform.LAS, key).name == f"{key}.json.gz"


@pytest.mark.parametrize(
    "key", ["", ".", "..", "../x", "a/b", "a\\b", "a b", "a.b", "C:x", "LA1_1\n", "ñ"]
)
def test_hostile_keys_are_rejected(key: str, tmp_path: Path) -> None:  # CT-11
    with pytest.raises(ValueError):
        raw_path(tmp_path, RawKind.MATCH, Platform.LAN, key)
