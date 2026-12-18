"""Smoke test: el paquete importa y expone versión."""

import srl_features


def test_version() -> None:
    assert srl_features.__version__ == "0.1.0"
