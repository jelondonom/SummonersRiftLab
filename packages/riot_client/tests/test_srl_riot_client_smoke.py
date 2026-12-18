"""Smoke test: el paquete importa y expone versión."""

import srl_riot_client


def test_version() -> None:
    assert srl_riot_client.__version__ == "0.1.0"
