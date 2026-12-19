"""Datos sintéticos compartidos."""

import duckdb
import pytest
from srl_features.synthetic import synthetic_clean


@pytest.fixture(scope="session")
def clean() -> duckdb.DuckDBPyConnection:
    """Muestra grande, de solo lectura: ningún test la modifica."""
    return synthetic_clean(400, seed=7)


@pytest.fixture
def scratch() -> duckdb.DuckDBPyConnection:
    """Muestra pequeña que cada test puede estropear."""
    return synthetic_clean(12, seed=3)
