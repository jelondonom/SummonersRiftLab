"""Quién puede importar a quién (CT-24, ADR 0002 §1 y docs/architecture.md)."""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

# Paquete -> otros paquetes del repo que puede importar
ALLOWED: dict[str, set[str]] = {
    "srl_schemas": set(),
    "srl_riot_client": {"srl_schemas"},
    "srl_ingestion": {"srl_schemas", "srl_riot_client"},
    "srl_data": {"srl_schemas"},
    "srl_features": {"srl_schemas", "srl_data"},
    "srl_ml": {"srl_schemas", "srl_data", "srl_features"},
    "srl_api": {"srl_schemas"},
}

SOURCES = {path.name: path for path in ROOT.glob("*/*/src/srl_*")}


def _imports(source: str) -> set[str]:
    """Paquetes `srl_*` que importa un módulo, también dentro de funciones."""
    names: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names.append(node.module or "")
    return {name.split(".")[0] for name in names if name.startswith("srl_")}


def test_every_package_has_a_rule() -> None:
    assert set(SOURCES) == set(ALLOWED)


@pytest.mark.parametrize("package", sorted(ALLOWED))
def test_package_respects_its_boundaries(package: str) -> None:
    broken = {
        f"{module.relative_to(ROOT).as_posix()} importa {name}"
        for module in SOURCES[package].rglob("*.py")
        for name in _imports(module.read_text(encoding="utf-8"))
        if name not in ALLOWED[package] | {package}
    }

    assert not broken


def test_the_import_scanner_sees_nested_and_from_imports() -> None:
    source = "def f():\n    import srl_ml.train\n    from srl_data import store\n"

    assert _imports(source) == {"srl_ml", "srl_data"}
