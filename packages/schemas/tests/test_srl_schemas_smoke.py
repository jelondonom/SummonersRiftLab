"""Smoke test: el paquete importa y expone versión."""

import srl_schemas


def test_version() -> None:
    assert srl_schemas.__version__ == "0.1.0"
