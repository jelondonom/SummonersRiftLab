"""Smoke test: el paquete importa y expone versión."""

import srl_api


def test_version() -> None:
    assert srl_api.__version__ == "0.1.0"
