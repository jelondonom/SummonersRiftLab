"""Data Dragon (ADR 0003 §6). Cliente aparte: sin key y contra otro dominio."""

import json
import logging
import re
from collections.abc import Collection
from pathlib import Path

import httpx
from srl_schemas.patch import Patch

from srl_ingestion.storage import write_atomic

BASE_URL = "https://ddragon.leagueoflegends.com"
LANGUAGE = "es_MX"  # el que usa el cliente de LAN
STATIC_FILES = ("champion.json", "item.json", "runesReforged.json")
_VERSION = re.compile(r"\d+(\.\d+)+", re.ASCII)

log = logging.getLogger(__name__)


class StaticDataError(RuntimeError):
    """Data Dragon no respondió lo esperado."""


async def _get(client: httpx.AsyncClient, path: str) -> bytes:
    """Contenido de un JSON de Data Dragon, tal como llega."""
    try:
        response = await client.get(path)
    except httpx.HTTPError:
        raise StaticDataError("Data Dragon: sin respuesta") from None
    if response.status_code != 200:
        raise StaticDataError(f"Data Dragon: {response.status_code}")
    try:
        json.loads(response.content)
    except ValueError:
        raise StaticDataError("Data Dragon: respuesta ilegible") from None
    return response.content


def _newest_version(versions: object, patch: Patch) -> str | None:
    """La versión más reciente del parche, o None. `versions` es un dato externo."""
    if not isinstance(versions, list):
        raise StaticDataError("Data Dragon: lista de versiones ilegible")
    matching = [
        tuple(int(part) for part in version.split("."))
        for version in versions
        if isinstance(version, str) and _VERSION.fullmatch(version)
    ]
    best = max((v for v in matching if v[:2] == tuple(patch)), default=None)
    return ".".join(map(str, best)) if best else None


async def fetch_static(
    data_dir: Path,
    patches: Collection[Patch],
    *,
    transport: httpx.AsyncBaseTransport | None = None,  # tests: httpx.MockTransport
) -> list[Path]:
    """Guarda cada archivo en `static/ddragon/<patch_id>/`. Omite los que ya existen."""
    missing = {
        patch: [
            path
            for name in STATIC_FILES
            if not (path := data_dir / "static" / "ddragon" / str(patch.patch_id) / name).exists()
        ]
        for patch in sorted(set(patches))
    }
    saved: list[Path] = []
    if not any(missing.values()):
        return saved
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30, transport=transport) as client:
        versions = json.loads(await _get(client, "/api/versions.json"))
        for patch, paths in missing.items():
            if not paths:
                continue
            version = _newest_version(versions, patch)
            if version is None:
                log.warning("Data Dragon todavía no tiene el parche %s", patch)
                continue
            for path in paths:
                content = await _get(client, f"/cdn/{version}/data/{LANGUAGE}/{path.name}")
                write_atomic(path, content)
                saved.append(path)
    return saved
