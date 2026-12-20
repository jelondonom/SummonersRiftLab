"""Exporta el contrato: `python -m srl_api.openapi` reescribe `services/api/openapi.json`.

Es una herramienta de desarrollo: se ejecuta desde el repo, no desde la imagen.
"""

import json
from pathlib import Path

from srl_api.config import Settings
from srl_api.main import create_app

OUTPUT = Path(__file__).resolve().parents[2] / "openapi.json"


def render() -> str:
    """OpenAPI estable: no depende de las variables de entorno."""
    schema = create_app(Settings()).openapi()
    return json.dumps(schema, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


if __name__ == "__main__":
    OUTPUT.write_text(render(), encoding="utf-8", newline="\n")
    print(f"Escrito {OUTPUT}")
