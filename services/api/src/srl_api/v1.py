"""Endpoints `/v1` (ADR 0004): solo lectura de agregados publicados, con caché por parche."""

import hashlib
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from sqlalchemy import Connection, Engine
from srl_schemas.api import (
    Champion,
    ChampionDetail,
    ChampionList,
    Curve,
    ErrorCode,
    Meta,
    Metric,
    PlatformFilter,
    Release,
    Role,
    SpikeList,
    TierBand,
)
from srl_schemas.patch import Patch

from srl_api import __version__
from srl_api.db import queries
from srl_api.errors import ContractError

CACHE_EXPLICIT_PATCH = "public, max-age=86400"
CACHE_LATEST = "public, max-age=300"

router = APIRouter(prefix="/v1", tags=["v1"])

ChampionId = Annotated[int, Path(ge=1, le=1_000_000)]
# [0-9] y no \d: otros dígitos Unicode no son un parche.
PatchParam = Annotated[str | None, Query(pattern=r"^[0-9]{1,2}\.[0-9]{1,2}$", examples=["16.24"])]


def _database(request: Request) -> Engine:
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise ContractError(503, ErrorCode.NOT_READY)
    return engine


Database = Annotated[Engine, Depends(_database)]


def _read(
    path: str, operation_id: str, model: type, params: tuple[str, ...] = ()
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Registra `GET` y `HEAD`. Un parámetro desconocido o repetido da 422 (no salta la caché)."""

    def check_params(request: Request) -> None:
        names = [name for name, _ in request.query_params.multi_items()]
        if len(names) != len(set(names)) or not set(names) <= set(params):
            raise ContractError(422, ErrorCode.INVALID_REQUEST)

    def register(endpoint: Callable[..., Any]) -> Callable[..., Any]:
        for method in ("GET", "HEAD"):
            router.add_api_route(
                path,
                endpoint,
                methods=[method],
                response_model=model,
                dependencies=[Depends(check_params)],
                operation_id=operation_id if method == "GET" else f"head_{operation_id}",
                include_in_schema=method == "GET",
            )
        return endpoint

    return register


def _not_modified(
    request: Request, response: Response, data_version: str, cache_control: str
) -> Response | None:
    """Pone ETag y Cache-Control. Devuelve el 304 si el cliente ya tiene esta versión."""
    etag = f'W/"{__version__}-{data_version}"'
    headers = {"ETag": etag, "Cache-Control": cache_control}
    sent = request.headers.get("if-none-match", "")
    if etag.removeprefix("W/") in (tag.strip().removeprefix("W/") for tag in sent.split(",")):
        return Response(status_code=304, headers=headers)
    response.headers.update(headers)
    return None


def _loads_digest(loads: Sequence[tuple[int, datetime]]) -> str:
    """Cambia con cualquier carga, también al volver a una publicación anterior."""
    text = ",".join(f"{patch_id}:{loaded_at.timestamp()}" for patch_id, loaded_at in loads)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


@dataclass(frozen=True)
class Published:
    """Publicación elegida para una petición y la conexión desde la que leerla."""

    connection: Connection
    patch_id: int
    release_id: str

    @property
    def patch(self) -> str:
        return str(Patch.from_id(self.patch_id))


@contextmanager
def _published(engine: Engine, patch: str | None) -> Iterator[Published]:
    patch_id = Patch.from_game_version(patch).patch_id if patch else None
    with queries.snapshot(engine) as connection:
        release = queries.release_of(connection, patch_id)
        if release is None:
            if patch_id is not None and queries.release_of(connection, None) is not None:
                raise ContractError(404, ErrorCode.PATCH_NOT_FOUND)
            raise ContractError(503, ErrorCode.NOT_READY)
        yield Published(connection, release.patch_id, release.release_id)


def _cache_for(patch: str | None) -> str:
    return CACHE_EXPLICIT_PATCH if patch else CACHE_LATEST


def _missing(published: Published, champion_id: int) -> ContractError:
    """Distingue un campeón que no está de un segmento sin muestra suficiente."""
    if queries.champion_doc(published.connection, published.patch_id, champion_id) is None:
        return ContractError(404, ErrorCode.CHAMPION_NOT_FOUND)
    return ContractError(404, ErrorCode.SEGMENT_NOT_AVAILABLE)


@_read("/meta", "get_meta", Meta)
def get_meta(request: Request, response: Response, engine: Database) -> Meta | Response:
    """Qué hay publicado y los mínimos vigentes."""
    with queries.snapshot(engine) as connection:
        rows = queries.releases(connection)
    if not rows:
        raise ContractError(503, ErrorCode.NOT_READY)
    digest = _loads_digest([(row.patch_id, row.loaded_at) for row in rows])
    if cached := _not_modified(request, response, digest, CACHE_LATEST):
        return cached
    releases = [
        Release(
            patch=str(Patch.from_id(row.patch_id)),
            release_id=row.release_id,
            generated_at=row.generated_at,
            games=row.games,
        )
        for row in rows
    ]
    return Meta(latest_patch=releases[0].patch, releases=releases)


@_read("/champions", "list_champions", ChampionList, ("patch",))
def list_champions(
    request: Request, response: Response, engine: Database, patch: PatchParam = None
) -> ChampionList | Response:
    """Campeones con datos en el parche, por nombre."""
    with _published(engine, patch) as published:
        if cached := _not_modified(request, response, published.release_id, _cache_for(patch)):
            return cached
        docs = queries.champion_docs(published.connection, published.patch_id)
    champions: list[Champion] = [ChampionDetail.model_validate(doc).champion for doc in docs]
    champions.sort(key=lambda champion: champion.name.casefold())
    return ChampionList(patch=published.patch, champions=champions)


@_read("/champions/{champion_id}", "get_champion", ChampionDetail, ("patch",))
def get_champion(
    request: Request,
    response: Response,
    engine: Database,
    champion_id: ChampionId,
    patch: PatchParam = None,
) -> ChampionDetail | Response:
    """Ficha con los segmentos que tienen muestra suficiente."""
    with _published(engine, patch) as published:
        if cached := _not_modified(request, response, published.release_id, _cache_for(patch)):
            return cached
        doc = queries.champion_doc(published.connection, published.patch_id, champion_id)
        if doc is None:
            raise ContractError(404, ErrorCode.CHAMPION_NOT_FOUND)
    return ChampionDetail.model_validate(doc)


@_read(
    "/champions/{champion_id}/curves",
    "get_curve",
    Curve,
    ("metric", "role", "tier", "platform", "patch"),
)
def get_curve(
    request: Request,
    response: Response,
    engine: Database,
    champion_id: ChampionId,
    metric: Metric,
    role: Role,
    tier: TierBand = TierBand.ALL,
    platform: PlatformFilter = PlatformFilter.ALL,
    patch: PatchParam = None,
) -> Curve | Response:
    """Curva del campeón y la de su rol, minuto a minuto."""
    with _published(engine, patch) as published:
        if cached := _not_modified(request, response, published.release_id, _cache_for(patch)):
            return cached
        doc = queries.curve_doc(
            published.connection, published.patch_id, champion_id, role, tier, platform, metric
        )
        if doc is None:
            raise _missing(published, champion_id)
    return Curve.model_validate(doc)


@_read(
    "/champions/{champion_id}/spikes",
    "get_spikes",
    SpikeList,
    ("role", "tier", "platform", "patch"),
)
def get_spikes(
    request: Request,
    response: Response,
    engine: Database,
    champion_id: ChampionId,
    role: Role,
    tier: TierBand = TierBand.ALL,
    platform: PlatformFilter = PlatformFilter.ALL,
    patch: PatchParam = None,
) -> SpikeList | Response:
    """Cambios de probabilidad de victoria asociados a ítems y niveles."""
    with _published(engine, patch) as published:
        if cached := _not_modified(request, response, published.release_id, _cache_for(patch)):
            return cached
        doc = queries.spike_doc(
            published.connection, published.patch_id, champion_id, role, tier, platform
        )
        if doc is None:
            raise _missing(published, champion_id)
    return SpikeList.model_validate(doc)
