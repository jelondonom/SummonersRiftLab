"""Smoke test: el paquete importa y expone versión."""

import srl_ingestion


def test_version() -> None:
    assert srl_ingestion.__version__ == "0.1.0"
