# ADR 0004 — Contrato de la API pública

- Estado: aceptado (PR #8), enmendado el 2026-12-20 y el 2026-12-23
- Fecha: 2026-12-19
- Tarea: W3-01, enmiendas W1-01c y W1-01d (cambios al final, en "Enmiendas")
- Depende de: ADR 0002 (privacidad) y ADR 0003 (tablas, `patch_id`, `player_key`)
- Afecta a: `data` (modelos), `ml` (publicación), `backend` (endpoints), `frontend` (tipos)

## Contexto

`ml` calcula, `backend` sirve y `frontend` muestra. Los tres trabajarán a la vez y necesitan el mismo
contrato. Cuatro hechos condicionan el diseño:

1. Los datos **solo cambian cuando se publica** un parche. Entre publicaciones, la misma URL da la
   misma respuesta: es un caso ideal para caché.
2. 20 000 partidas son 200 000 filas de jugador. Si hay unas 260 combinaciones campeón-rol (estimación),
   quedan ~770 de media, y al partir por parche, elo y plataforma bajan a decenas. **Muchos segmentos no tendrán
   muestra suficiente**, y el contrato debe decirlo.
3. La política de Riot prohíbe dictar decisiones al jugador y mostrar historial individual sin opt-in.
4. `srl_ml` y `srl_api` no se importan entre sí.

## Opciones consideradas

| Tema | Opciones | Elegida y por qué |
|---|---|---|
| Paso de `ml` a la API | A) `ml` escribe en PostgreSQL · B) `ml` deja archivos y `backend` los carga | **B**. La base tiene un solo dueño y `ml` no conoce sus tablas |
| Almacén de la API | A) servir los archivos · B) PostgreSQL | **B**, porque el plan maestro lo fija. A sería más simple para datos de solo lectura; si el hosting de Postgres resulta caro, el cambio no toca el contrato |
| Forma en la base | A) una fila por punto de curva · B) un documento JSONB por curva | **B**. La API siempre devuelve la curva entera: una lectura por clave |
| Farm | A) endpoint propio · B) curva con `metric=cs` más la referencia del rol | **B**. Es la misma forma de datos. Menos código y menos tipos |
| Comparador | A) endpoint propio · B) dos peticiones de curva | **B**. Cada curva se cachea una vez y sirve para cualquier pareja |
| Segmento sin muestra | A) 200 con aviso · B) 404 con código propio | **B**. La ficha ya lista los segmentos disponibles, así que la web no debería pedir otros |
| Nombres en JSON | A) `camelCase` · B) `snake_case` | **B**. Igual en Python, base y tipos TS, sin conversiones |

## Decisión

### 1. Flujo y dueños

```text
srl_ml --> published/*.jsonl --> srl_api (cargador) --> PostgreSQL --> /v1 --> openapi.json --> tipos TS
```

| Pieza | Dueño | Ruta |
|---|---|---|
| Modelos de respuesta | `data` | `srl_schemas/api.py` |
| Archivos publicados | `ml` | `<SRL_DATA_DIR>/published/patch_id=1624/` |
| Tablas, migraciones, cargador y endpoints | `backend` | `services/api` |
| OpenAPI exportado | `backend` | `services/api/openapi.json`, en Git |
| Tipos TS | `frontend` | generados desde ese archivo |

- `srl_ml` y `srl_api` usan **los mismos modelos**. Lo publicado es lo que se responde, sin
  transformaciones intermedias.
- La API nunca llama a Riot ni lee `raw/`, `clean/` o `features/`.

### 2. Modelos de respuesta

```python
# srl_schemas/api.py
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

MIN_GAMES = 100  # partidas por segmento publicado
MIN_PLAYERS = 30  # jugadores distintos por segmento publicado
MIN_GAMES_PER_POINT = 50  # partidas que siguen vivas en ese minuto

PatchLabel = Annotated[str, Field(pattern=r"^\d{1,2}\.\d{1,2}$", examples=["16.24"])]


class ApiModel(BaseModel):
    """Base de la API. Un campo de más es un error: evita publicar algo por descuido."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Role(StrEnum):
    TOP = "TOP"
    JUNGLE = "JUNGLE"
    MIDDLE = "MIDDLE"
    BOTTOM = "BOTTOM"
    UTILITY = "UTILITY"


class TierBand(StrEnum):
    """Tier oficial de Riot, agrupado. ALL incluye a quien no tiene tier conocido."""

    ALL = "all"
    EMERALD = "emerald"
    DIAMOND = "diamond"
    MASTER_PLUS = "master_plus"


class PlatformFilter(StrEnum):
    ALL = "all"
    LAN = "la1"
    LAS = "la2"


class Metric(StrEnum):
    """Valores acumulados hasta ese minuto."""

    GOLD = "gold"
    CS = "cs"
    XP = "xp"
    DAMAGE = "damage"


class Segment(ApiModel):
    """A qué grupo de partidas corresponde un dato."""

    patch: PatchLabel
    role: Role
    tier: TierBand = TierBand.ALL
    platform: PlatformFilter = PlatformFilter.ALL


class Sample(ApiModel):
    """Tamaño de la muestra. Por debajo del mínimo, el dato no se publica."""

    games: int = Field(ge=MIN_GAMES)
    players: int = Field(ge=MIN_PLAYERS)


class SegmentInfo(ApiModel):
    segment: Segment
    sample: Sample


class Champion(ApiModel):
    """Fila de la lista de campeones."""

    champion_id: int
    key: str  # id de Data Dragon, sirve para la imagen
    name: str
    roles: list[Role]  # solo roles con muestra suficiente


class ChampionList(ApiModel):
    patch: PatchLabel
    champions: list[Champion]


class ChampionDetail(ApiModel):
    """Ficha: la web solo ofrece los segmentos de esta lista."""

    patch: PatchLabel
    champion: Champion
    segments: list[SegmentInfo]


class CurvePoint(ApiModel):
    minute: int = Field(ge=0)
    games: int = Field(ge=MIN_GAMES_PER_POINT)
    p10: float
    p25: float
    p50: float
    p75: float
    p90: float


class Curve(ApiModel):
    """Curva de un campeón y, para comparar, la de todos los campeones de ese rol."""

    champion_id: int
    segment: Segment
    metric: Metric
    sample: Sample
    points: list[CurvePoint] = Field(min_length=1)
    baseline: list[CurvePoint] = Field(min_length=1)


class Spike(ApiModel):
    """Asociación observada, no causa. `delta` es el cambio en probabilidad de victoria."""

    kind: Literal["item", "level"]
    ref_id: int  # id del ítem o número de nivel
    label: str
    median_minute: float = Field(ge=0)
    delta: float = Field(ge=-1, le=1)
    ci_low: float = Field(ge=-1, le=1)  # intervalo del 95 %
    ci_high: float = Field(ge=-1, le=1)
    sample: Sample


class SpikeList(ApiModel):
    """Ordenada por `median_minute`, nunca por `delta`: no es un ranking."""

    champion_id: int
    segment: Segment
    spikes: list[Spike]


class Release(ApiModel):
    """Una publicación de datos de un parche."""

    patch: PatchLabel
    release_id: str = Field(pattern=r"^[a-z0-9-]{8,40}$")
    generated_at: AwareDatetime
    games: int = Field(ge=0)


class Meta(ApiModel):
    latest_patch: PatchLabel
    releases: list[Release]  # del más nuevo al más antiguo
    min_games: int = MIN_GAMES
    min_players: int = MIN_PLAYERS


class ErrorCode(StrEnum):
    INVALID_REQUEST = "invalid_request"  # 422
    PATCH_NOT_FOUND = "patch_not_found"  # 404
    CHAMPION_NOT_FOUND = "champion_not_found"  # 404
    SEGMENT_NOT_AVAILABLE = "segment_not_available"  # 404
    RATE_LIMITED = "rate_limited"  # 429
    NOT_READY = "not_ready"  # 503, aún no hay ninguna publicación
    INTERNAL = "internal"  # 500


class ApiError(ApiModel):
    """Único formato de error. `message` es para desarrolladores, sin detalles internos."""

    code: ErrorCode
    message: str
    request_id: str
```

### 3. Endpoints

Todos son `GET`, sin autenticación y bajo `/v1`. `/health` sigue fuera de la versión.

| Ruta | Parámetros | Respuesta | Errores propios |
|---|---|---|---|
| `/v1/meta` | — | `Meta` | 503 |
| `/v1/champions` | `patch` | `ChampionList` | 404 |
| `/v1/champions/{champion_id}` | `patch` | `ChampionDetail` | 404 |
| `/v1/champions/{champion_id}/curves` | `metric`, `role`, `tier`, `platform`, `patch` | `Curve` | 404 |
| `/v1/champions/{champion_id}/spikes` | `role`, `tier`, `platform`, `patch` | `SpikeList` | 404 |

- `metric` y `role` son obligatorios. `tier` y `platform` valen `all` si faltan.
- Sin `patch` se usa el último publicado. La respuesta siempre dice cuál es.
- Cualquier valor fuera de los enums, o un **parámetro desconocido**, da 422. Así nadie se salta la caché
  con `?x=1`, `?x=2`…
- No hay paginación: son 173 campeones como máximo por parche.
- Los errores usan `ApiError`, también el 422, que reemplaza el formato propio de FastAPI. Se declaran en
  OpenAPI para que el frontend tenga el tipo.
- Se incluyen las dos colas (420 y 440). El `tier` de cada jugador es el de la cola de esa partida.

Qué página usa qué:

| Página (F5) | Peticiones |
|---|---|
| Lista | `meta` y `champions` |
| Ficha | `champions/{id}`, `curves` por métrica y `spikes` |
| Comparador | dos `curves` con el mismo segmento |

**Fuera de la v1**: stacks (dependen del spike del ADR 0002), arquetipos y probabilidad de victoria por
minuto. Se añadirán cuando exista el modelo. Añadir endpoints no rompe nada.

### 4. Muestra mínima

| Regla | Valor | Por qué |
|---|---|---|
| Partidas por segmento | **100** | Con 100, el p10 se apoya en ~10 partidas y su error típico es de ±3 puntos de percentil. Con 30 serían 3 partidas y ±5,5 |
| Jugadores distintos | **30** | Evita que el dato describa a unos pocos jugadores que repiten campeón, y que se les pueda reconocer |
| Partidas por punto de curva | **50** | Las partidas terminan a distinta hora. La curva se corta cuando quedan pocas, en vez de oscilar |

Se aplica en **tres sitios**, para que un fallo en uno no publique datos:

1. `srl_ml` no genera el segmento.
2. Los modelos lo rechazan al escribir y al cargar (`ge=MIN_GAMES`).
3. PostgreSQL tiene un `CHECK` con los mismos valores.

`players` sale de contar `player_key` (ADR 0003). La clave nunca se publica; solo el conteo.

**Qué segmentos se publican.** Se calculan los cuatro cruces de `tier` y `platform`, incluido `all`, y se
publican los que llegan al mínimo. No se rellenan huecos con datos de otro segmento: sería mostrar un
dato con la etiqueta equivocada. Si falta, la web ofrece los segmentos de la ficha.

El valor exacto se revisa con datos reales. Cambiarlo es editar tres constantes y una migración.

### 5. Publicación

```text
<SRL_DATA_DIR>/published/patch_id=1624/
  release.json      # un Release; se escribe al final
  champions.jsonl   # un ChampionDetail por línea
  curves.jsonl      # una Curve por línea
  spikes.jsonl      # una SpikeList por línea
```

- Sin `release.json`, la publicación está incompleta y el cargador la rechaza.
- `release_id` es nuevo en cada publicación (p. ej. `1624-20261219t103000`). Lleva segundos: dos
  publicaciones en el mismo minuto deben dar otro ETag. El mismo parche puede publicarse varias veces, por
  ejemplo al reentrenar.
- Curvas y spikes solo de segmentos que su ficha lista en `ChampionDetail.segments`. Una línea con otro
  rechaza la publicación entera: la ficha y sus curvas deben coincidir. Al revés no: un segmento de la ficha
  puede no tener curvas.
- **Datos sintéticos.** Si `clean/` viene de datos generados, `srl_ml` añade `-synthetic` al `release_id`
  (p. ej. `1624-20261219t103000-synthetic`). El cargador solo lo acepta con `SRL_API_ENV=local`; sin la
  variable se asume producción. La web reconoce el sufijo y avisa de que los datos son falsos.
- `srl_ml` pasa a importar `srl_schemas` directamente. No crea ningún ciclo.

```python
# srl_api/loader.py
from pathlib import Path

from srl_schemas.api import Release


def load_release(published_dir: Path, database_url: str) -> Release:
    """Valida todos los archivos y reemplaza el parche en una sola transacción.

    Si una línea no cumple el modelo, no cambia nada.
    """
    ...
```

Se ejecuta a mano (`python -m srl_api.loader <carpeta>`), con un usuario de base que puede escribir. La
API usa **otro usuario, de solo lectura**.

### 6. Tablas de PostgreSQL

Son de `backend`, con Alembic. Forma mínima:

| Tabla | Clave primaria | Resto |
|---|---|---|
| `releases` | `patch_id` | `release_id`, `generated_at`, `loaded_at`, `games` |
| `champions` | `patch_id`, `champion_id` | `doc` JSONB (`ChampionDetail`) |
| `curves` | `patch_id`, `champion_id`, `role`, `tier`, `platform`, `metric` | `games`, `players`, `doc` JSONB (`Curve`) |
| `spikes` | `patch_id`, `champion_id`, `role`, `tier`, `platform` | `doc` JSONB (`SpikeList`) |

- Las tres últimas tienen clave foránea a `releases`, con borrado en cascada.
- `curves` lleva `CHECK (games >= 100 AND players >= 30)`. Los de `spikes` van dentro del documento y los
  valida el modelo.
- Ninguna tabla tiene `match_id`, `player_key` ni PUUID.

### 7. Caché por parche

La respuesta depende solo de la URL, de la publicación y de la versión del código. De ahí sale el ETag:

```text
Datos de un parche:  W/"<versión de la API>-<release_id>"
/v1/meta:            W/"<versión de la API>-<huella de todas las cargas>"
```

| Petición | `Cache-Control` |
|---|---|
| Con `patch` explícito | `public, max-age=86400` |
| Sin `patch`, y `/v1/meta` | `public, max-age=300` |
| Errores 4xx y 5xx | `no-store` |
| `/health` | `no-store` |

- Con `If-None-Match` igual, se responde **304 sin leer el documento**: basta con el `release_id`.
- Si se vuelve a publicar un parche, un navegador puede tardar hasta 24 h en verlo. Es aceptable para
  datos históricos. La web pide siempre `meta` primero y usa el parche explícito que recibe.
- `/v1/meta` lista **todos** los parches, así que su ETag debe cambiar con cualquier carga. La huella son los
  16 primeros caracteres hexadecimales del SHA-256 de `patch_id:loaded_at` de **cada** fila de `releases`,
  del parche más nuevo al más antiguo. `loaded_at` entra en segundos desde 1970: la zona horaria no influye.
- Cambia al cargar un parche antiguo, al volver a una publicación anterior, al recargar la misma y al quitar
  un parche de la base.
- `generated_at` no sirve: al cargar un parche antiguo, o al volver a una publicación anterior, el máximo puede
  no cambiar. El cliente recibiría un 304 con la lista vieja.
- `loaded_at` lo pone PostgreSQL en cada carga. No sale en la respuesta JSON.
- No hace falta Redis: la caché HTTP y una lectura por clave primaria bastan.

### 8. Seguridad y límites

- **Solo `GET`** y `HEAD`. CORS con lista cerrada de orígenes, como ya está en `srl_api.main`.
- Límite por IP: **120 peticiones por minuto**. Al pasarlo, 429 con `Retry-After` y `ApiError`. Dónde se
  aplica (proxy o aplicación) lo deciden `backend` y `devops` según el hosting.
- Consultas siempre con parámetros enlazados. Los enums se validan antes de llegar a la base.
- Logs con `request_id`, ruta, estado y duración. Sin la IP completa.
- La documentación interactiva de FastAPI se desactiva en producción: no funciona con la CSP actual y
  `openapi.json` ya está en el repo.

### 9. OpenAPI y evolución

- `backend` exporta `services/api/openapi.json` y lo sube a Git. Un test falla si no coincide con el
  código. Así `frontend` genera sus tipos **sin levantar la API**.
- Cada endpoint tiene un `operation_id` fijo: `get_meta`, `list_champions`, `get_champion`, `get_curve`,
  `get_spikes`.
- **Se puede** en `/v1`: añadir endpoints, parámetros opcionales y campos nuevos.
- **Exige `/v2` y un ADR**: quitar o renombrar campos, cambiar un tipo o el significado de un valor.
- El frontend debe ignorar campos que no conozca.

### 10. Reparto para trabajar en paralelo

| Quién | Entrega | Espera a |
|---|---|---|
| `data` | `srl_schemas/api.py` con tests | este ADR |
| `backend` | Endpoints, tablas, cargador y `openapi.json`, con datos sintéticos | `srl_schemas/api.py` |
| `ml` | Escritura de `published/` | `srl_schemas/api.py` y sus modelos |
| `frontend` | Páginas con respuestas simuladas a partir de los tipos | el primer `openapi.json` |

`backend` no espera a `ml`: genera en sus tests una publicación sintética.

## Cumplimiento de la política de Riot

| Regla | Cómo la cumple |
|---|---|
| Solo post-partida | Agregados de partidas terminadas. La API no acepta una partida en curso |
| Sin MMR/ELO ni rankings | `tier` es el oficial y solo filtra. No hay ordenaciones por win rate ni puntuaciones |
| No dictar decisiones | `Spike` muestra una asociación con su intervalo y su muestra. Se ordena por minuto, no por efecto. Los textos de la web describen: "suele…", nunca "compra…" |
| Historial individual con opt-in | Ningún endpoint acepta jugador ni partida. `extra="forbid"` impide colar un campo |
| Sin Arena | Solo colas 420 y 440 |
| Aviso legal visible | Lo muestra la web en el pie de página |

## Consecuencias

**A favor**

- Los cuatro agentes trabajan a la vez contra los mismos modelos.
- Cambiar de modelo estadístico no cambia la API: solo se publica de nuevo.
- Casi todo el tráfico se resuelve con caché.

**En contra**

- Con 20 000 partidas, muchos cruces de `tier` y `platform` no se publicarán. La web debe llevarlo bien.
- Documentos JSONB: no se puede consultar dentro de una curva con SQL simple. Hoy no hace falta.
- Publicar es un paso manual de dos comandos.

**Dependencias nuevas** (las añade el gerente, cuando empiece `backend`):

- `srl-api`: `sqlalchemy>=2`, `alembic`, `psycopg[binary]`, ya previstas en el plan maestro.
- `srl-ml`: `srl-schemas` declarada de forma directa.

## Fuera de este ADR

Modelos estadísticos (`ml`), diseño visual (`frontend`), proveedor de hosting (decide el usuario) y perfiles
individuales con RSO (F7).

## Enmiendas

**2026-12-20 (W1-01c).**

| Sección | Cambio | Origen |
|---|---|---|
| 7 | El ETag de `/v1/meta` sale de `loaded_at`, no de `release_id` por `generated_at` | decisión (`backend`) |

**2026-12-23 (W1-01d).** Ajusta el ADR a lo programado en W3-04c (PR #47).

| Sección | Cambio | Origen |
|---|---|---|
| 5 | El cargador rechaza curvas y spikes de un segmento que la ficha no lista | decisión (`backend`) |
| 5 | Sufijo `-synthetic`: solo se carga con `SRL_API_ENV=local` | decisión (`ml`, `backend`) |
| 5 | `release_id` con segundos | código de `srl_ml` |
| 7 | El ETag de `/v1/meta` es una huella de todas las cargas, no el `loaded_at` más reciente | código de W3-04c |
