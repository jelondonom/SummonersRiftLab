"""Smoke test: el paquete importa y expone versión."""

import srl_ml


def test_version() -> None:
    assert srl_ml.__version__ == "0.1.0"
