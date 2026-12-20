"""Línea de comandos. Único sitio que lee `SRL_DATA_DIR` y configura los logs.

python -m srl_ingestion crawl --max-matches 200
python -m srl_ingestion static
python -m srl_ingestion verify
python -m srl_ingestion revalidate
"""

import argparse
import asyncio
import json
import logging
import os
import sys
from collections.abc import Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import httpx
from pydantic import ValidationError
from srl_riot_client import (
    RankedQueue,
    RiotAuthError,
    RiotClient,
    RiotRateLimitError,
    RiotSettings,
)
from srl_schemas.match import Match
from srl_schemas.patch import Patch
from srl_schemas.platform import Platform
from srl_schemas.raw import RawKind, RawRecord, load_raw

from srl_ingestion.crawler import CrawlConfig, Crawler, CrawlReport, FormatChangedError
from srl_ingestion.revalidate import revalidate
from srl_ingestion.state import AlreadyRunningError
from srl_ingestion.static_data import StaticDataError, fetch_static
from srl_ingestion.storage import RAW, Storage, StorageError
from srl_ingestion.verify import verify_raw

_QUEUES = {"solo": RankedQueue.SOLO, "flex": RankedQueue.FLEX}
STOPPED = 2  # código de salida cuando hay que mirar algo antes de reanudar

log = logging.getLogger("srl_ingestion")


def _positive(text: str) -> int:
    value = int(text)
    if value <= 0:
        raise argparse.ArgumentTypeError("debe ser mayor que 0")
    return value


def _date(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=UTC)


def _patch(text: str) -> Patch:
    return Patch.from_game_version(text)


def _parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--data-dir",
        type=Path,
        default=Path(os.environ.get("SRL_DATA_DIR", "data")),
        help="por defecto, SRL_DATA_DIR o data/ en la carpeta actual",
    )
    parser = argparse.ArgumentParser(prog="python -m srl_ingestion")
    commands = parser.add_subparsers(dest="command", required=True)

    crawl = commands.add_parser("crawl", parents=[common], help="descarga partidas")
    crawl.add_argument("--max-matches", type=_positive, help="total de partidas completas")
    crawl.add_argument("--max-pages", type=_positive, help="páginas de league por división")
    crawl.add_argument("--since", type=_date, help="AAAA-MM-DD; por defecto, hace 14 días")
    crawl.add_argument("--platform", nargs="+", type=Platform, default=list(Platform))
    crawl.add_argument("--queue", nargs="+", choices=_QUEUES, default=list(_QUEUES))

    static = commands.add_parser("static", parents=[common], help="descarga Data Dragon")
    static.add_argument("--patch", nargs="+", type=_patch, help="p. ej. 16.24; por defecto, raw/")

    commands.add_parser("verify", parents=[common], help="cuenta lo descargado")
    commands.add_parser("revalidate", parents=[common], help="recupera la cuarentena")
    return parser


def patches_in_raw(data_dir: Path) -> set[Patch]:
    """Parches de las partidas guardadas. Ignora lo que no se puede leer."""
    patches: set[Patch] = set()
    for kind, _, _, path in Storage(data_dir).files(RAW):
        if kind is not RawKind.MATCH:
            continue
        try:
            match = load_raw(path.read_bytes(), RawRecord[Match]).payload
            patches.add(Patch.from_game_version(match.info.game_version))
        except (OSError, ValueError):
            continue
    return patches


async def _crawl(
    args: argparse.Namespace, settings: RiotSettings, transport: httpx.AsyncBaseTransport | None
) -> CrawlReport:
    config = CrawlConfig(
        platforms=tuple(args.platform),
        queues=tuple(_QUEUES[name] for name in args.queue),
        since=args.since,
        max_matches=args.max_matches,
        max_pages=args.max_pages,
    )
    async with RiotClient(settings, transport=transport) as client:
        crawler = Crawler(client, args.data_dir, config)
        try:
            return await crawler.run()
        finally:  # también si se corta: se sabe hasta dónde llegó
            log.info("resumen: %s", asdict(crawler.report))


def main(
    argv: Sequence[str] | None = None, *, transport: httpx.AsyncBaseTransport | None = None
) -> int:
    """`transport` es para los tests."""
    args = _parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        if args.command == "verify":
            print(json.dumps(asdict(verify_raw(args.data_dir)), indent=2))
        elif args.command == "revalidate":
            print(json.dumps(asdict(revalidate(args.data_dir)), indent=2))
        elif args.command == "static":
            patches = args.patch or patches_in_raw(args.data_dir)
            saved = asyncio.run(fetch_static(args.data_dir, patches, transport=transport))
            log.info("parches: %d, archivos nuevos: %d", len(patches), len(saved))
        else:
            try:
                settings = RiotSettings()  # lee .env
            except ValidationError:
                log.error("RIOT_API_KEY falta o no es válida (revisa el .env)")
                return STOPPED
            asyncio.run(_crawl(args, settings, transport))
    except RiotAuthError as error:
        log.error("detenido (%s): revisa la key antes de reintentar", error)
        return STOPPED
    except RiotRateLimitError as error:
        log.error("detenido (%s): reanuda más tarde", error)
        return STOPPED
    except (AlreadyRunningError, FormatChangedError, StaticDataError, StorageError) as error:
        log.error("detenido: %s", error)
        return STOPPED
    except KeyboardInterrupt:
        log.warning("cortado; se puede reanudar")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
