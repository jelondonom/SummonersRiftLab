"""Patch: lectura de gameVersion y orden numérico."""

import pytest
from hypothesis import given
from hypothesis import strategies as st
from srl_schemas.patch import Patch


@pytest.mark.parametrize("game_version", ["16.24.712.1234", "16.24"])
def test_from_game_version(game_version: str) -> None:
    assert Patch.from_game_version(game_version) == Patch(16, 24)


@pytest.mark.parametrize(
    "bad", ["", "16", "16.", ".24", "a.b", "16.24-beta", "16.24\n", " 16.24", "16.100", "١٦.٢٤"]
)
def test_from_game_version_rejects(bad: str) -> None:
    with pytest.raises(ValueError, match="gameVersion"):
        Patch.from_game_version(bad)


def test_order_is_numeric() -> None:
    assert Patch(16, 9) < Patch(16, 10) < Patch(17, 1)
    assert Patch(16, 9).patch_id == 1609
    assert str(Patch(16, 9)) == "16.9"


@given(st.integers(1, 99), st.integers(0, 99), st.integers(1, 99), st.integers(0, 99))
def test_patch_id_roundtrip_and_order(a: int, b: int, c: int, d: int) -> None:
    first, second = Patch(a, b), Patch(c, d)

    assert Patch.from_id(first.patch_id) == first
    assert (first.patch_id < second.patch_id) == (first < second)
