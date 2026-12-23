# ADR 0002 — Contratos de ingesta y datos

- Estado: aceptado (PR #4), enmendado el 2026-12-19, el 2026-12-20 y el 2026-12-23
- Fecha: 2026-12-18
- Tarea: W1-01, enmiendas W1-01b, W1-01c y W1-01d (cambios al final, en "Enmiendas")
- Afecta a: `data` (W1-02), `ingestion` (W1-03 y crawler), `ml` (spike de stacks)

## Contexto

`data` e `ingestion` van a trabajar a la vez. Necesitan saber qué entrega cada uno sin leer el
código del otro. Seis hechos condicionan el diseño:

1. Los límites de Riot se aplican **por key y por región de enrutamiento** [1]. `la1`, `la2` y
   `americas` tienen cada uno su cuota. LAN y LAS comparten la de `americas` (match-v5, account-v1).
2. match-v5 **no trae el elo** de los jugadores. Solo sale de league-v4 [2].
3. Riot cifra los PUUID **por titular de key** [3]. Los datos bajados con keys de titulares
   distintos no se pueden cruzar por PUUID.
4. Riot documenta que **omite los campos vacíos**: un número ausente vale 0 y un texto ausente es
   `""` [1]. Un modelo con todo obligatorio rechazaría partidas correctas.
5. El detalle trae nombres, IDs y señales de conducta de los 10 jugadores. No los necesitamos.
6. Descargar es lo caro. Con 100 llamadas cada 2 min salen 25 partidas/min como máximo:
   20 000 partidas son **13 h 20 min**, sin contar las llamadas de IDs.

## Opciones consideradas

| Tema | Opciones | Elegida y por qué |
|---|---|---|
| Qué devuelve el cliente | A) modelos validados · B) JSON crudo | **B**. W1-03 no espera a W1-02, y el crudo conserva campos que hoy no modelamos. Coste: quien lo usa debe validar |
| Formato crudo | A) JSONL por lotes · B) SQLite con blobs · C) un `.json.gz` por documento | **C**. Escritura atómica, sin colas corruptas, y el archivo es el checkpoint. Coste: muchos archivos |
| Checkpoint de partidas | A) tabla de "hechas" · B) existencia del archivo | **B**. Una tabla puede contradecir al disco; el archivo no |
| Algoritmo de límite | A) token bucket · B) registro deslizante · C) librería externa | **B**. Un bucket de 20 con recarga de 20/s deja pasar casi 40 en un segundo. El registro no supera el límite en ninguna ventana y no añade dependencias |
| Campos numéricos ausentes | A) error · B) valor 0 | **B**, por el punto 4. Coste: un campo renombrado por Riot parecería 0; lo detecta `fields_never_seen` (sección 6) |
| Modelo de eventos | A) unión discriminada · B) modelo plano con opcionales | **B**. Riot añade tipos sin avisar; una unión cerrada rompería la lectura |
| PUUID en disco | A) real · B) seudónimo · C) no guardarlo | **A**, solo en `raw/`, `quarantine/` y `state/`. Sin él no se puede unir partida con elo ni pedir más IDs |

## Decisión

### 1. Dependencias y dueños

La flecha significa "es importado por". No hay ciclos.

```text
srl_schemas --> srl_riot_client --> srl_ingestion
srl_schemas ----------------------> srl_ingestion
srl_schemas --> srl_data --> srl_features --> srl_ml
```

- `srl_data` y `srl_ingestion` **nunca se importan entre sí**. Se comunican por archivos en
  `raw/`, con el formato definido en `srl_schemas.raw`.
- `srl_schemas` no importa ningún otro `srl_*`. No hace red ni toca el disco.

| Modelos | Dueño | Regla |
|---|---|---|
| Lo que Riot **responde** (match, timeline, league, account), `Platform`, `Patch`, sobre crudo | `data`, en `srl_schemas` | Única definición en el monorepo |
| Lo que **pedimos** (`RankedQueue`, `Tier`, `ApexTier`, `Division`), errores, limitador | `ingestion`, en `srl_riot_client` | No se usan fuera de la ingesta |
| Estado del crawler e informe de verificación | `ingestion`, en `srl_ingestion` | Privado |

| Tarea | Escribe en | Entrega | No necesita |
|---|---|---|---|
| W1-02 (`data`) | `packages/schemas`, `packages/data`, diccionario | secciones 2 y 3 | el cliente |
| W1-03 (`ingestion`) | `packages/riot_client` | secciones 4 y 5 | los modelos de W1-02 |
| Crawler W2-05 (`ingestion`, después de ambas) | `packages/ingestion` | sección 6, con HTTP simulado | la API key |

Los fixtures de la ola 1 son **sintéticos**, escritos a mano por cada agente en su propio `tests/`,
con PUUID inventados. Tras el piloto se cambian por grabaciones anonimizadas.

### 2. `srl_schemas`: modelos de Riot

- **Nombres**: atributos en `snake_case`; el alias `camelCase` de Riot se genera solo.
- **Campos nuevos de Riot**: se ignoran al leer y se conservan en el crudo. Modelarlos después **no
  obliga a descargar otra vez**.
- **Errores sin datos personales**: `hide_input_in_errors=True`, para que el texto del error no repita un
  PUUID o un nombre. Reglas de uso en la sección 7.
- **Obligatorios** (sin valor por defecto): identidad, claves de unión y valores que nunca son 0. Si
  falta uno, el documento va a cuarentena; en league-v4 solo se salta esa entrada (sección 3).
- **Contadores**: valen 0 si Riot no los envía (punto 4 del contexto).
- **Valores de texto** (roles, tipos de evento): `str`, no enum. Un valor nuevo no rompe la lectura.

```python
# srl_schemas/base.py
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class RiotModel(BaseModel):
    """Base de todo DTO de Riot."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="ignore",
        frozen=True,
        hide_input_in_errors=True,
    )
```

```python
# srl_schemas/platform.py
from enum import StrEnum


class Platform(StrEnum):
    """Servidores soportados. Fuente única para todo el monorepo."""

    LAN = "la1"
    LAS = "la2"
```

```python
# srl_schemas/patch.py
from typing import NamedTuple, Self


class Patch(NamedTuple):
    """Parche. Se ordena como números: 16.9 va antes que 16.10 (como texto, no)."""

    major: int
    minor: int

    @classmethod
    def from_game_version(cls, game_version: str) -> Self:
        """`"16.24.712.1234"` -> `Patch(16, 24)`. ValueError si no tiene ese formato."""
        ...

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}"
```

`Patch` es la clave del split temporal de `ml`. Riot confirma que las dos primeras partes de
`gameVersion` identifican el parche [2]. El ADR 0003 le añade `patch_id`, el entero que usan las
particiones.

```python
# srl_schemas/league.py
from srl_schemas.base import RiotModel


class LeagueEntry(RiotModel):
    """Un jugador de league-v4 `entries` (Iron a Diamond). El payload es una lista."""

    puuid: str
    queue_type: str
    tier: str
    rank: str


class ApexLeagueItem(RiotModel):
    puuid: str


class ApexLeague(RiotModel):
    """Liga completa de Master, Grandmaster o Challenger."""

    tier: str
    queue: str
    entries: list[ApexLeagueItem]
```

No se modelan **ni se guardan** `leaguePoints`, `wins` ni `losses`: el elo es solo una etiqueta para
segmentar curvas.
Así el contrato no da pie a un ranking alternativo.

El esquema de la comunidad [6] marca `tier`, `rank` y `queue` como opcionales. Aquí son obligatorios:
una entrada sin elo o sin cola no sirve para segmentar y no se usa. Se valida **entrada por
entrada**: una mala no arrastra a las demás de su página (sección 3).

```python
# srl_schemas/account.py
from srl_schemas.base import RiotModel


class Account(RiotModel):
    """account-v1. Riot puede omitir nombre y tag. No se guarda en disco en F1."""

    puuid: str
    game_name: str | None = None
    tag_line: str | None = None
```

```python
# srl_schemas/match.py
from pydantic import Field

from srl_schemas.base import RiotModel


class MatchMetadata(RiotModel):
    match_id: str


class PerkStats(RiotModel):
    """Fragmentos de estadística elegidos."""

    offense: int = 0
    flex: int = 0
    defense: int = 0


class PerkStyleSelection(RiotModel):
    perk: int


class PerkStyle(RiotModel):
    style: int
    description: str = ""  # primaryStyle o subStyle
    selections: list[PerkStyleSelection] = Field(default_factory=list)


class Perks(RiotModel):
    """Runas. `ml` las resta de `championStats` en el spike de stacks."""

    stat_perks: PerkStats = Field(default_factory=PerkStats)
    styles: list[PerkStyle] = Field(default_factory=list)


class MatchParticipant(RiotModel):
    # Obligatorios
    participant_id: int  # 1..10, une con el timeline
    puuid: str  # une con league-v4 para saber el elo
    team_id: int  # 100 o 200
    champion_id: int
    champion_name: str
    win: bool
    game_ended_in_early_surrender: bool  # marca los remakes
    time_played: int  # segundos
    champ_level: int
    # Riot los omite si están vacíos
    team_position: str = ""  # TOP, JUNGLE, MIDDLE, BOTTOM, UTILITY o "" si no hay rol
    champ_experience: int = 0
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    gold_earned: int = 0
    total_minions_killed: int = 0
    neutral_minions_killed: int = 0
    total_damage_dealt_to_champions: int = 0
    item0: int = 0  # 0 = casilla vacía
    item1: int = 0
    item2: int = 0
    item3: int = 0
    item4: int = 0
    item5: int = 0
    item6: int = 0
    perks: Perks = Field(default_factory=Perks)


class MatchInfo(RiotModel):
    platform_id: str  # "LA1" / "LA2", en mayúsculas
    queue_id: int  # 420 o 440
    game_version: str  # de aquí sale el parche
    game_start_timestamp: int  # epoch en ms
    game_duration: int  # segundos
    end_of_game_result: str | None = None
    participants: list[MatchParticipant]


class Match(RiotModel):
    metadata: MatchMetadata
    info: MatchInfo
```

```python
# srl_schemas/timeline.py
from pydantic import Field

from srl_schemas.base import RiotModel


class ChampionStats(RiotModel):
    """Estadísticas para power spikes y para el spike de stacks."""

    health_max: int
    ability_power: int = 0
    armor: int = 0
    attack_damage: int = 0
    attack_speed: int = 0
    magic_resist: int = 0


class DamageStats(RiotModel):
    total_damage_done_to_champions: int = 0


class ParticipantFrame(RiotModel):
    participant_id: int
    level: int
    champion_stats: ChampionStats
    damage_stats: DamageStats
    total_gold: int = 0
    current_gold: int = 0
    xp: int = 0
    minions_killed: int = 0
    jungle_minions_killed: int = 0


class TimelineEvent(RiotModel):
    """Evento plano: los campos que no aplican a `type` quedan en None."""

    type: str
    timestamp: int  # ms desde el inicio de la partida
    participant_id: int | None = None
    item_id: int | None = None
    before_id: int | None = None  # ITEM_UNDO
    after_id: int | None = None  # ITEM_UNDO
    level: int | None = None
    skill_slot: int | None = None
    level_up_type: str | None = None
    killer_id: int | None = None
    victim_id: int | None = None
    assisting_participant_ids: list[int] | None = None
    team_id: int | None = None
    killer_team_id: int | None = None
    monster_type: str | None = None
    monster_sub_type: str | None = None
    building_type: str | None = None
    tower_type: str | None = None


class TimelineFrame(RiotModel):
    timestamp: int = 0  # el primer frame empieza en 0
    participant_frames: dict[int, ParticipantFrame] | None = None  # claves 1..10
    events: list[TimelineEvent] = Field(default_factory=list)


class TimelineMetadata(RiotModel):
    match_id: str


class TimelineInfo(RiotModel):
    frame_interval: int
    frames: list[TimelineFrame]


class Timeline(RiotModel):
    metadata: TimelineMetadata
    info: TimelineInfo
```

Los modelos no filtran partidas. Descartar remakes o roles vacíos es limpieza de `srl_data`.

### 3. `srl_schemas.raw`: la entrega de ingestion a data

Funciones puras, sin disco ni red. `srl_ingestion` escribe los bytes y `srl_data` los lee.

```python
# srl_schemas/raw.py
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, JsonValue

from srl_schemas.platform import Platform

REDACTED_KEYS: frozenset[str] = frozenset(
    {
        # Identidad: nos basta el PUUID
        "gameName",
        "tagLine",
        "riotIdGameName",
        "riotIdName",
        "riotIdTagline",
        "summonerId",
        "summonerName",
        "summonerLevel",
        "profileIcon",
        # Conducta de un jugador: fuera del alcance del producto
        "PlayerBehavior",
        "causedGameEndFromIGNBSurrender",
        "wasPremadeWithIGNBGameEndCauser",
        "wasPremadeWithSevereTransgressor",
        "wasSevereTransgressor",
        # Resultados de liga: sin ellos no hay base para un ranking propio
        "leaguePoints",
        "wins",
        "losses",
    }
)


class RawKind(StrEnum):
    LEAGUE_ENTRIES = "league_entries"  # payload: list[LeagueEntry]
    LEAGUE_APEX = "league_apex"  # payload: ApexLeague
    MATCH = "match"  # payload: Match
    TIMELINE = "timeline"  # payload: Timeline


class RawRecord[PayloadT](BaseModel):
    """Sobre que envuelve cada respuesta de Riot."""

    # Manda la configuración del modelo exterior: sin esto, el error mostraría el payload
    model_config = ConfigDict(hide_input_in_errors=True)

    version: Literal[1] = 1
    kind: RawKind
    platform: Platform
    key: str
    fetched_at: AwareDatetime  # UTC
    payload: PayloadT


def redact(payload: JsonValue) -> JsonValue:
    """Copia sin las claves de REDACTED_KEYS, a cualquier profundidad."""
    ...


def raw_path(root: Path, kind: RawKind, platform: Platform, key: str) -> Path:
    """`root/kind/platform/key.json.gz`. `root` es `<data_dir>/raw` o `<data_dir>/quarantine`.

    ValueError si key no cumple [A-Za-z0-9_-]+ de principio a fin (`fullmatch`).
    """
    ...


def dump_raw(record: RawRecord[JsonValue]) -> bytes:
    """JSON UTF-8 comprimido con gzip. No redacta: hay que llamar antes a `redact`."""
    ...


def load_raw[RecordT: BaseModel](blob: bytes, record_type: type[RecordT]) -> RecordT:
    """Uso: load_raw(blob, RawRecord[Match]).

    ValueError si el gzip está corrupto. ValidationError, que también es ValueError, si el
    contenido no cumple el modelo.
    """
    ...
```

```text
<SRL_DATA_DIR>/                         # por defecto, data/ en la raíz del repo
  raw/                                  # contrato entre ingestion y data
    league_entries/la1/2026-12-18_RANKED_SOLO_5x5_EMERALD_II_p0001.json.gz
    league_apex/la1/2026-12-18_RANKED_SOLO_5x5_MASTER.json.gz
    match/la1/LA1_1234567890.json.gz
    timeline/la1/LA1_1234567890.json.gz
  quarantine/                           # misma estructura; no cumplió el modelo
  state/ingestion.sqlite                # privado de ingestion; data no lo abre
```

Reglas del contrato:

- **La carpeta raíz es siempre un parámetro** `Path`. Solo los puntos de entrada leen `SRL_DATA_DIR`.
  Es necesario: cada agente trabaja en su worktree y `data/` no se comparte entre ellos.
- **Qué raíz recibe cada función**: `raw_path` recibe la carpeta de la etapa (`<data_dir>/raw` o
  `<data_dir>/quarantine`). Todo lo demás, incluido `srl_data`, recibe `data_dir`.
- **Escribe** solo `srl_ingestion`; `srl_data` abre `raw/` en solo lectura.
- `payload` es el JSON de Riot completo, salvo `REDACTED_KEYS`. Se redacta **antes** de tocar disco.
- **league-v4 se guarda por página y se valida por entrada**, tanto en `league_entries` como en
  `league_apex`. La página va completa a `raw/`, también con sus entradas inválidas. Por eso **quien lee
  debe validar entrada por entrada**, saltar las malas y contarlas. Leer la página de golpe con
  `RawRecord[list[LeagueEntry]]` o `RawRecord[ApexLeague]` la rechazaría entera por una sola entrada.
- **Coherencia**: la carpeta de plataforma, el prefijo del ID, `platform` del sobre y `platformId` de la
  partida dicen lo mismo. Lo comprueba `verify_raw`.
- Escritura atómica: archivo `.tmp` en la misma carpeta y `os.replace`. Quien lee solo mira
  `*.json.gz`, así que nunca ve un archivo a medias.
- **Clave de deduplicación**: `matchId`. Dos archivos de la misma partida tendrían la misma ruta, así
  que no pueden coexistir.
- Una partida está **completa** si existen su `match` y su `timeline`. `srl_data` ignora las demás.
- El elo se obtiene cruzando `puuid` con la foto de league-v4 de fecha más cercana. Es el elo **al
  hacer la foto**, no al jugar: hay que documentarlo como aproximación.
- **Un titular de key por carpeta de datos**, por el punto 3 del contexto. Al cambiar de titular se
  empieza con una carpeta nueva.
- Cambiar el sobre de forma incompatible sube `version` y exige un ADR.

El parche no va en la ruta: solo se conoce después de descargar, y hay que saber si la partida ya
existe **antes**. Particionar por parche corresponde al Parquet de la ola 2.

### 4. `srl_riot_client`: API pública

Transporte puro: autentica, limita, reintenta y devuelve **JSON crudo**. No valida contra modelos ni
escribe archivos. `Platform`, `Region`, `platform_url` y `regional_url` ya existen y no cambian.

```python
# srl_riot_client/params.py
from enum import StrEnum


class RankedQueue(StrEnum):
    SOLO = "RANKED_SOLO_5x5"
    FLEX = "RANKED_FLEX_SR"

    @property
    def queue_id(self) -> int:
        """Código de cola en match-v5."""
        return 420 if self is RankedQueue.SOLO else 440


class Tier(StrEnum):
    IRON = "IRON"
    BRONZE = "BRONZE"
    SILVER = "SILVER"
    GOLD = "GOLD"
    PLATINUM = "PLATINUM"
    EMERALD = "EMERALD"
    DIAMOND = "DIAMOND"


class ApexTier(StrEnum):
    MASTER = "MASTER"
    GRANDMASTER = "GRANDMASTER"
    CHALLENGER = "CHALLENGER"


class Division(StrEnum):
    I = "I"  # noqa: E741
    II = "II"
    III = "III"
    IV = "IV"
```

```python
# srl_riot_client/client.py
from dataclasses import dataclass, field
from datetime import datetime
from types import TracebackType
from typing import Self

import httpx
from pydantic import JsonValue

from srl_riot_client.limiter import RateLimiter
from srl_riot_client.params import ApexTier, Division, RankedQueue, Tier
from srl_riot_client.routing import Platform
from srl_riot_client.settings import RiotSettings


@dataclass(frozen=True, slots=True)
class RiotPayload:
    data: JsonValue = field(repr=False)  # sin redactar: fuera del repr para no filtrar PUUID
    fetched_at: datetime  # con zona horaria UTC


class RiotClient:
    """Una sola instancia por proceso: atiende LAN y LAS y comparte el limitador."""

    def __init__(
        self,
        settings: RiotSettings,
        *,
        limiter: RateLimiter | None = None,
        transport: httpx.AsyncBaseTransport | None = None,  # tests: httpx.MockTransport
    ) -> None: ...

    async def __aenter__(self) -> Self: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

    # league-v4, host de plataforma
    async def get_league_entries(
        self,
        platform: Platform,
        queue: RankedQueue,
        tier: Tier,
        division: Division,
        page: int = 1,
    ) -> RiotPayload:
        """Una página. Una lista vacía significa que no hay más."""
        ...

    async def get_apex_league(
        self, platform: Platform, queue: RankedQueue, tier: ApexTier
    ) -> RiotPayload: ...

    # match-v5, host regional
    async def get_match_ids(
        self,
        platform: Platform,
        puuid: str,
        queue: RankedQueue,
        *,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        start: int = 0,
        count: int = 100,
    ) -> list[str]:
        """`start_time` y `end_time` se envían como epoch en segundos. `count` de 1 a 100."""
        ...

    async def get_match(self, match_id: str) -> RiotPayload:
        """La región sale del prefijo (`LA1_`, `LA2_`). Otro prefijo: ValueError."""
        ...

    async def get_timeline(self, match_id: str) -> RiotPayload: ...

    # account-v1, host regional
    async def get_account_by_riot_id(
        self, platform: Platform, game_name: str, tag_line: str
    ) -> RiotPayload:
        """Nombre y tag se codifican para la URL (espacios, `/`, tildes)."""
        ...
```

Qué devuelve cada método y con qué se valida:

| Método | Endpoint | Host | Devuelve | Modelo |
|---|---|---|---|---|
| `get_league_entries` | `/lol/league/v4/entries/{queue}/{tier}/{division}?page=` | plataforma | JSON | `list[LeagueEntry]` |
| `get_apex_league` | `/lol/league/v4/{master,grandmaster,challenger}leagues/by-queue/{queue}` | plataforma | JSON | `ApexLeague` |
| `get_match_ids` | `/lol/match/v5/matches/by-puuid/{puuid}/ids` | regional | `list[str]` | — |
| `get_match` | `/lol/match/v5/matches/{matchId}` | regional | JSON | `Match` |
| `get_timeline` | `/lol/match/v5/matches/{matchId}/timeline` | regional | JSON | `Timeline` |
| `get_account_by_riot_id` | `/riot/account/v1/accounts/by-riot-id/{gameName}/{tagLine}` | regional | JSON | `Account` |

`get_account_by_riot_id` existe, pero **el crawler de F1 no lo usa**. Queda para la orden `forget` (ADR
0003 §5) y para perfiles con opt-in.

```python
# srl_riot_client/errors.py
class RiotError(Exception):
    """Base. El mensaje lleva método y estado; nunca la key, cabeceras, URL, PUUID ni nombre."""

    def __init__(self, method: str, status: int | None = None) -> None:
        super().__init__(f"{method}: {status if status is not None else 'sin respuesta'}")
        self.method = method  # p. ej. "match-v5.match"
        self.status = status


class RiotAuthError(RiotError):
    """401 o 403: key ausente, vencida o bloqueada, o ruta incorrecta."""


class RiotNotFoundError(RiotError):
    """404."""


class RiotRequestError(RiotError):
    """Otro 4xx: la petición está mal hecha."""


class RiotRateLimitError(RiotError):
    """429 tras agotar los reintentos."""


class RiotUnavailableError(RiotError):
    """Fallo temporal tras agotar los reintentos: red caída o cuerpo ilegible."""


class RiotServerError(RiotUnavailableError):
    """5xx."""


class RiotTimeoutError(RiotUnavailableError):
    """Sin respuesta a tiempo."""
```

| Situación | Cliente | Crawler |
|---|---|---|
| 401, 403 | falla ya | **se detiene**: insistir arriesga la key |
| 404 | falla ya | marca la partida como omitida y sigue |
| Otro 4xx | falla ya | omite el elemento y lo registra |
| 429 | espera y reintenta | se detiene; se reanuda más tarde |
| 5xx, timeout, red, JSON ilegible | backoff con jitter | deja pendiente y sigue |

Reintentos: máximo 5 intentos por llamada. Backoff exponencial con jitter completo, base 1 s y tope
60 s. Timeout de 10 s por intento. `Retry-After` manda sobre el backoff y no se recorta.

**El traceback tampoco filtra.** La excepción de `httpx` lleva la URL, con el PUUID o el nombre. Por eso
el cliente lanza sus errores con `raise ... from None`. Un test busca una key y un PUUID canario en
`traceback.format_exc()` y en los logs.

Seguridad de la key: va solo en la cabecera `X-Riot-Token`, nunca en la URL. No se siguen
redirecciones. Los loggers de `httpx` y `httpcore` suben a `WARNING`, porque en niveles más bajos escriben
la URL completa.

### 5. Rate limiter

```python
# srl_riot_client/limiter.py
import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping


class RateLimiter:
    """Registro deslizante por ámbito. Reloj y espera inyectables para los tests."""

    def __init__(
        self,
        app_limits: Mapping[int, int],  # {segundos: llamadas}, p. ej. {1: 20, 120: 100}
        *,
        margin: float = 0.25,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None: ...

    async def acquire(self, host: str, method: str) -> None:
        """Espera hasta que la app y el método tengan cupo, y lo consume."""
        ...

    def update_limits(self, host: str, method: str, headers: Mapping[str, str]) -> None:
        """Ajusta las ventanas con X-App-Rate-Limit y X-Method-Rate-Limit."""
        ...

    def block(self, host: str, method: str | None, seconds: float) -> None:
        """Pausa un método, o el host entero si method es None."""
        ...

    async def pause(self, seconds: float) -> None:
        """Espera sin consumir cupo (backoff). Usa el `sleep` inyectado."""
        ...
```

Cada llamada consume cupo en **dos ámbitos**, ambos con el host como clave:

| Llamada | Ámbito de app | Ámbito de método |
|---|---|---|
| entries de LAN | `la1` | `la1` + `league-v4.entries` |
| entries de LAS | `la2` | `la2` + `league-v4.entries` |
| match de LAN | **`americas`** | `americas` + `match-v5.match` |
| match de LAS | **`americas`** | `americas` + `match-v5.match` |

LAN y LAS comparten el cupo de `americas` sin código especial, porque la clave sale del host de la URL.

- Cada ventana guarda los instantes de sus últimas N llamadas. Hay cupo si la más antigua salió hace
  más de `ventana + margin`. El margen cubre la variación de la red.
- Comprobar y anotar ocurre sin ningún `await` en medio, así que en un solo event loop **no hace
  falta un lock**. Si no hay cupo, se duerme y se vuelve a comprobar.
- Las cabeceras tienen el formato `20:1,100:120` (`llamadas:segundos`) [4]. Mandan sobre la
  configuración. El límite de método se desconoce hasta la primera respuesta; mientras, rige el de app.
- Ante un 429:
  - `X-Rate-Limit-Type: application` pausa el host entero durante `Retry-After`.
  - `method`, `service` o sin cabecera pausa solo ese método en ese host.
  - Si falta `Retry-After`, se usa el backoff. Pasa cuando el 429 viene del servicio interno [4].
- `block` y `pause` no son lo mismo. `block` anota una pausa que respetan **todas** las llamadas de ese
  ámbito, y se usa con un 429. `pause` hace esperar **solo a quien la llama**, y se usa para el backoff tras
  un 5xx o un fallo de red. Está en el limitador para que los tests controlen toda espera con un solo
  `sleep`.
- Cada reintento vuelve a pasar por `acquire`.
- El estado vive en memoria: **un solo proceso por key**. Tras reiniciar puede llegar un 429, que se
  absorbe con `Retry-After`.

### 6. Crawler: idempotencia, reanudación y prueba de "20k sin duplicados"

La regla para no repetir partidas es una sola: **si el archivo existe en `raw/` o en `quarantine/`,
no se descarga**. `state/ingestion.sqlite` evita repetir búsquedas y vigila `forgotten.json`:

| Tabla | Columnas | Para qué |
|---|---|---|
| `player_scan` | `platform`, `queue`, `puuid` (los tres son la PK), `scanned_until` | pedir solo IDs nuevos, con `start_time` |
| `match_queue` | `match_id` (PK), `status` (`pending` o `skipped`), `reason` | no perder IDs ya encontrados ni insistir en un 404 |
| `forgotten` | `players`, en una sola fila | saber cuántas personas debe tener `private/forgotten.json` (ADR 0003 §5) |

- La clave de `player_scan` es triple porque un mismo jugador puede tener partidas en las dos colas. Con
  solo el PUUID, buscar en SOLO ocultaría las de FLEX.
- **Los IDs se paginan**: se suma 100 a `start` hasta recibir menos de 100.
- Los IDs de **todas las páginas** y el `scanned_until` del jugador se guardan en **la misma transacción**.
  Si se corta a mitad, ese jugador se busca de nuevo.
- `scanned_until` es la hora de **inicio** de la búsqueda **menos 2 h**. Así no se pierde una partida que
  estaba en curso al buscar. Repetir IDs no cuesta nada: ya se deduplican.
- Borrar el SQLite nunca causa descargas repetidas de partidas; solo repite búsquedas. La cifra de
  `forgotten` se vuelve a tomar del archivo al arrancar.
- El SQLite se abre en modo exclusivo. Un segundo crawler falla al arrancar, en vez de gastar el cupo.
- Si hay `match` pero no `timeline`, al reanudar se pide solo lo que falta.
- Se descartan los IDs sin prefijo `LA1_` o `LA2_` (p. ej. jugadores que cambiaron de servidor).
- Antes de escribir se valida contra `srl_schemas`, siempre con `RawRecord[Modelo]`. Si falla, va a
  `quarantine/`, también redactado.
- Nada que contenga a una persona excluida llega a disco (ADR 0003 §5).
- En league-v4 el crawler solo usa los PUUID de las entradas válidas. A `quarantine/` va únicamente un
  documento roto como tal:

  | Documento | `raw/` | `quarantine/` |
  |---|---|---|
  | `league_entries` | es una lista, aunque tenga entradas inválidas | no es una lista |
  | `league_apex` | trae `tier`, `queue` y una lista `entries`, aunque tenga entradas inválidas | falta alguno de los tres |

- Una página con entradas pero **ninguna válida** también va a `raw/` y cuenta como documento fallido
  para el corte de 20. `verify_raw` no la suma en `unreadable_files`: el archivo se lee bien, lo malo son
  sus entradas. Estas, como cualquier entrada que no valida, cuentan en `invalid_league_entries`.
- Con 20 documentos fallidos seguidos **del mismo tipo** el crawler se detiene: Riot probablemente cambió el
  formato. Se corrige el modelo, se revalida la cuarentena y se reanuda.

**Salir de la cuarentena.** El crawler nunca vuelve a pedir lo que está en `quarantine/`. Sin una salida, un
error nuestro en un modelo dejaría esos documentos fuera para siempre. Un comando los revalida **sin red
y sin key**:

```bash
python -m srl_ingestion revalidate
```

```python
# srl_ingestion/revalidate.py
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class RevalidateReport:
    """Solo conteos: se puede pegar en un PR."""

    recovered: int  # archivos que salieron enteros de la cuarentena
    still_invalid: int  # archivos que siguen en cuarentena
    unreadable: int  # gzip o sobre dañado; no se tocan
    errors: Mapping[str, int]  # "missing info.participants.*.puuid" -> veces


def revalidate(data_dir: Path) -> RevalidateReport:
    """Pasa a `raw/` lo que ya cumple el modelo. No usa la red ni `RiotSettings`."""
    ...
```

- Aplica `redact` otra vez, porque `REDACTED_KEYS` pudo crecer, y valida con `RawRecord[Modelo]`. Conserva
  el `fetched_at` original: es la fecha del dato, no la del arreglo.
- **Primero escribe en `raw/`** (archivo temporal y `os.replace`) **y después quita la copia de
  `quarantine/`**. Si se corta en medio, el documento está en los dos sitios y basta con repetir.
- Si el documento ya está en `raw/`, no se sobrescribe: solo se borra la copia en cuarentena.
- Las entradas inválidas de league no pasan por aquí: ya están en `raw/`. Tras corregir el modelo, basta
  con volver a leer la página.
- Abre el SQLite en modo exclusivo, igual que el crawler: no pueden correr a la vez.
- `errors` lleva tipo y ruta del campo, con `*` en lugar de los índices. Nunca el valor.
- Un archivo ilegible no se puede recuperar. Si se borra a mano, el crawler lo descarga de nuevo.
- Después hay que repetir `build_clean` (ADR 0003).

La prueba de F1 no se fía del crawler. Relee los archivos y cuenta por **contenido**, no por nombre:

```python
# srl_ingestion/verify.py
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class IngestReport:
    """Conteos, sin PUUID ni IDs de partida.

    `unmodeled_keys` son nombres que envía Riot: una persona los lee antes de pegar el
    informe en un sitio público (H-18).
    """

    complete_matches: int  # con match y timeline legibles
    distinct_match_ids: int  # valores distintos de metadata.matchId entre las completas
    id_mismatches: int  # nombre, carpeta, sobre, matchId y platformId no coinciden entre sí
    incomplete_matches: int  # falta match o timeline
    unreadable_files: int  # gzip corrupto o documento que no cumple el modelo
    invalid_league_entries: int  # entradas de league que no validan, en páginas legibles
    quarantined_files: int
    remakes: int  # incluidos en complete_matches
    by_segment: Mapping[str, int]  # "LA1|420|16.24" -> partidas
    fields_never_seen: tuple[str, ...]  # contadores modelados que Riot nunca envió
    unmodeled_keys: tuple[str, ...]  # claves de Riot sin modelo; solo nombres, nunca valores


def verify_raw(data_dir: Path) -> IngestReport:
    """Recorre raw/ y cuenta quarantine/, en solo lectura. No usa la red ni el SQLite."""
    ...
```

El criterio de F1 se cumple si, a la vez:

1. `complete_matches >= 20_000`.
2. `distinct_match_ids == complete_matches`.
3. `id_mismatches == 0` y `unreadable_files == 0`.
4. `fields_never_seen` está vacío. Un campo que no aparece en ninguna partida es un nombre mal
   escrito o renombrado por Riot, no un cero.

`invalid_league_entries` no entra en el criterio: cambia qué jugadores se buscan, no las partidas. Un
valor alto en el piloto indica que Riot cambió el formato de league.

Además, un test en CI corta el crawler a mitad, lo reanuda con `httpx.MockTransport` y comprueba que
cada `match` y cada `timeline` se pidió una sola vez.

**Se descarga por etapas.** El crawler se construye antes, con HTTP simulado y sin key. Las dos descargas
las lanza **el usuario**:

1. **Piloto de 200 partidas.** Mide el peso en disco y valida los modelos con datos reales. Además se
   revisa `unmodeled_keys`: `redact` es una lista negra, así que un campo personal nuevo de Riot se
   guardaría sin avisar. Si aparece uno, se añade a `REDACTED_KEYS` y se borra lo descargado.
2. **El resto**, hasta 20 000. `unmodeled_keys` se vuelve a revisar con cada parche nuevo.

### 7. Privacidad

| Dato | ¿Se guarda? | Dónde |
|---|---|---|
| PUUID (ya cifrado por Riot para nuestra key) | Sí | Solo `raw/`, `quarantine/` y `state/`, en local |
| `gameName`, `tagLine`, `summonerId`, nivel, icono | **No** | Se redactan antes de escribir |
| Señales de conducta de un jugador | **No** | Se redactan antes de escribir |
| Puntos de liga, victorias y derrotas | **No** | Se redactan antes de escribir |
| Respuesta de account-v1 | **No** en F1 | Solo en memoria |

Cómo se cumple "historial individual solo con opt-in":

- **El PUUID no sale de la carpeta de datos cruda.** `srl_data` lo usa para asignar elo y no lo
  escribe en el Parquet. Si `ml` necesita agrupar por jugador, recibe un seudónimo (ADR de la ola 2).
- PostgreSQL, la API y la web solo reciben agregados por campeón, rol, elo y parche.
- Ninguna función de `srl_data`, `srl_features`, `srl_ml` o `srl_api` acepta un PUUID o Riot ID para
  devolver las partidas de esa persona. Añadirla exige un ADR, opt-in y RSO (F7).
- Un agregado con muy pocas partidas puede delatar a alguien. El mínimo se fija en el ADR de la API.
- Ni logs, ni informes, ni fixtures, ni PR llevan PUUID o nombres reales.

Cómo se evita que un error los filtre:

- `hide_input_in_errors=True` va en `RiotModel` **y** en `RawRecord`, porque manda el modelo exterior.
- Se valida siempre con `RawRecord[...]`. Un `TypeAdapter(list[LeagueEntry])` suelto sí muestra el valor.
- De un `ValidationError` solo se registran el tipo de error, la ruta del campo y el conteo. La lista de
  `errors()` no se registra: trae el valor recibido aunque esté activada la opción.

Cómo se trabaja con los datos crudos en una sesión de agente:

- Lo que una sesión imprime sale del PC hacia el proveedor del modelo. `data` y `ml` leen `raw/` **solo
  con código** y muestran conteos, esquemas o agregados. Nunca un registro.
- Cuando exista `clean/` (ADR 0003), `ml` usa solo esa capa.

**Cuándo se borra el crudo** (decisión del usuario). Mientras tanto se conserva, porque hace falta para
reconstruir `clean/`.

| Cuándo | Qué se borra |
|---|---|
| Al cerrar el proyecto | `raw/`, `quarantine/` y `state/` |
| Al cambiar de titular de key | Lo mismo, en la carpeta del titular anterior. Sus PUUID ya no sirven (punto 3 del contexto) |
| A petición de una persona | Solo lo suyo, con la orden `forget` (ADR 0003 §5) |

- `clean/`, `rejected/`, `features/` y `private/` se borran con el crudo del que salieron: son datos seudónimos.
- `published/` y PostgreSQL pueden quedarse: solo tienen agregados.
- También cuentan las copias: otra carpeta, otro disco o un backup.

### 8. Protocolo del spike de stacks

**Pregunta.** ¿En qué campeones e ítems con stacks se puede estimar su número, minuto a minuto, con lo
que trae el timeline?

**Punto de partida.** El timeline no trae un contador de stacks [2]. Pero algunos stacks suben una
estadística que **sí** aparece en `championStats`. La idea es despejar lo que sobra:

`residuo = estadística observada − base por nivel − ítems − runas`

| Grupo (hipótesis por confirmar) | Casos | Señal candidata |
|---|---|---|
| A. Suben una estadística visible | Veigar, Cho'Gath, Sion, Thresh, Senna, Heartsteel, Dark Seal, Mejai's | residuo de AP, vida máxima, armadura o AD |
| B. No suben una estadística visible | Nasus, Smolder, Aurelion Sol, Kindred, Bard | solo indirecta: CS, tiempo, asesinatos |

| Punto | Definición |
|---|---|
| Ejecuta | `ml`, en `notebooks/`. `ingestion` solo entrega los datos |
| Cuándo | Al llegar a ~2 000 partidas, después del piloto y en paralelo a la descarga. No la bloquea: el crudo ya conserva todo `championStats` |
| Muestra | Mínimo 30 partidas por caso, de un solo parche, sin remakes. Si un caso no llega, su veredicto es "muestra insuficiente" |
| Datos estáticos | Data Dragon de ese mismo parche, descargado por `ingestion` (ADR 0003). Las runas elegidas salen de `perks` |
| Control | Por cada estadística, 3 campeones **sin** stacks y sin otra fuente oculta de ella. Su residuo debería ser ~0 |
| Límite de esfuerzo | Un notebook y un PR. Si el método del residuo no funciona, se cierra con veredicto negativo |
| Entregable | Notebook reproducible y un ADR corto con la tabla de veredictos por caso. El ADR lo escribe `architect` con los datos de `ml` |

El control suple la falta de una cifra real de stacks: mide cuánto se equivoca el método cuando la
respuesta correcta es cero.

Un caso es **inferible** si cumple las tres condiciones:

1. En los controles, el error absoluto mediano del residuo es ≤ 5 % de la estadística observada. Solo
   cuentan los frames donde esa estadística llega a un **valor mínimo**: 50 en AP. Cerca de 0, un
   porcentaje no significa nada. `ml` fija el mínimo de las demás **antes** de mirar los casos.
2. En el caso, el residuo no baja en ≥ 95 % de los pasos entre frames (los stacks permanentes no
   bajan). No aplica a Dark Seal y Mejai's, que pierden stacks al morir: ahí debe bajar tras la muerte.
3. En el último frame, la mediana del residuo supera el percentil 95 de los controles.

| Veredicto | Consecuencia |
|---|---|
| Inferible | Entra en el modelo 4 del plan como "stacks estimados", con su error |
| Solo indirecto | Se usan CS o tiempo con su propio nombre. **Nunca** se presentan como stacks |
| No inferible o muestra insuficiente | Sale del modelo 4 y se documenta |

**Éxito del spike**: los 13 casos tienen veredicto con evidencia, aunque todos sean negativos.
**Fracaso**: algún caso queda sin veredicto. Un "no se puede" documentado también resuelve el riesgo
de F1; en ese caso el usuario decide si se recorta el modelo 4.

### 9. Canal para llamadas reales a Riot (decide el usuario)

| Opción | A favor | En contra |
|---|---|---|
| **A. PC del usuario**, en un clon aparte | Sin costo. La key no sale de su máquina. Sin límite de horas. Datos ya en local | El PC debe estar encendido ~14 h, aunque se puede cortar y reanudar. Lo lanza el usuario |
| B. GitHub Actions con secret | No ocupa el PC. Se puede programar | 6 h máximo por job. Hay que sacar los datos como artefactos y **este repo es público**: otras personas podrían bajarlos con sus PUUID. Cualquier workflow con acceso al secret puede filtrarlo |
| C. Servidor pequeño en la nube | Corre solo durante días | Costo mensual, otra máquina que asegurar y otra copia de la key |

**Recomendación: A**, con estas condiciones:

- **La key nunca vive en el repo ni en los worktrees.** Solo en un clon aparte, fuera de las carpetas de
  los agentes (p. ej. `C:\srl-runner`), con su `.env` y su carpeta de datos. Las sesiones de agentes
  corren en el mismo PC y podrían leerla. Esta es la única barrera real (hallazgo H-01).
- Una regla `deny` sobre `.env` y sobre ese clon es la **segunda** capa, no la primera: no cubre un script
  que abra el archivo. La pone el gerente.
- La key la lee solo `RiotSettings`. Ninguna otra herramienta carga ese `.env`; `just` tampoco, para no
  dársela a pytest y a cada dependencia (hallazgo H-02).
- Los agentes reciben la ruta de `raw/` por `SRL_DATA_DIR`, nunca la key. Leen los datos con código y
  no imprimen registros de jugadores.
- **Personal key** en vez de la de desarrollo: mismo límite (20/s y 100 cada 2 min), pero la de
  desarrollo caduca cada 24 h [1]. La pide el usuario en el portal de Riot. Conviene tenerla
  **antes** del piloto.

El diseño no depende de esta elección: cambia quién lanza el crawler, no el código.

### 10. Pendiente del usuario

Nada de esto bloquea el trabajo con datos sintéticos. Lo marcado con (*) va **antes del piloto**.

| Tema | Recomendación |
|---|---|
| Canal y protección de la key (*) | Opción A de la sección 9, con clon aparte y regla `deny` |
| Personal key (*) | Pedirla: la de desarrollo caduca cada 24 h |

## Cumplimiento de la política de Riot

Revisada contra `docs/context/riot-policy.md` y la política publicada [5].

| Regla | Cómo la cumple este diseño |
|---|---|
| Solo post-partida | Solo match-v5, league-v4 y account-v1. El cliente no incluye spectator-v5 |
| Sin MMR/ELO ni ranking alternativo | No se guardan ni se modelan puntos de liga, victorias ni derrotas. El tier oficial solo segmenta |
| No dictar decisiones | Esta capa entrega datos; no recomienda nada |
| Historial individual con opt-in | Sección 7 |
| No identificar jugadores ocultos | No se guardan nombres ni se cruzan identidades |
| No ser "data broker" | El crudo no se publica ni se comparte |
| Key protegida | Solo en el `.env` del clon que ejecuta, cabecera y HTTPS |
| Sin datos de Arena | Solo colas 420 y 440 |

## Consecuencias

**A favor**

- W1-02 y W1-03 avanzan en paralelo: no comparten carpetas ni esperan código del otro.
- No hacen falta dependencias nuevas en la ola 1. Para tests async basta el plugin de `anyio` (ya llega
  con `httpx`) y para simular HTTP, `httpx.MockTransport`.
- Cortar el crawler en cualquier momento es seguro.

**En contra**

- Dos archivos por partida: 20 000 partidas son 40 000 archivos. Es manejable. Si se apunta a cientos
  de miles, habrá que compactar con un ADR nuevo.
- `Platform` existe dos veces durante la ola 1. El primer paso del crawler es que
  `srl_riot_client.routing` la importe de `srl_schemas.platform`; el import público no cambia.
- Lo redactado no se recupera sin volver a descargar.
- Los modelos salen de la documentación, no de respuestas reales. Qué campos omite Riot en la práctica
  lo confirma el piloto de 200 partidas.

## Fuera de este ADR

Parquet, particiones, limpieza y descarga de Data Dragon (ADR 0003) y contrato de la API (ADR 0004).

## Enmiendas

**2026-12-19 (W1-01b).** Origen: `docs/coordination/decisions.md`, `docs/security/W1-06-hallazgos.md` (H) y
los hallazgos de `qa` citados en `tests/PLAN.md` (A).

| Sección | Cambio | Origen |
|---|---|---|
| 2, 3, 7 | `hide_input_in_errors` en `RiotModel` y `RawRecord`; qué se registra de un error | decisión, H-06 |
| 2 | `perks` en `MatchParticipant` | decisión (`ml`) |
| 3 | Raíz de `raw_path` y de las demás funciones | decisión, A-05 |
| 3 | `gameName` y `tagLine` en `REDACTED_KEYS` | decisión (`data`) |
| 3 | `load_raw` lanza `ValueError` con un gzip corrupto | decisión, A-03 |
| 3, 6 | Coherencia entre carpeta, prefijo, sobre y `platformId` | A-06 |
| 4 | `raise ... from None`; `RiotPayload` no muestra `data` en su `repr` | decisión, H-07, A-01 |
| 6 | Clave triple de `player_scan` y paginación de IDs | decisión, A-02 |
| 6 | league-v4 se valida entrada por entrada | decisión (`ingestion`) |
| 5 | `RateLimiter.pause()` entra en la API | gerente (`ingestion` ya la implementa) |
| 6 | Comando `revalidate`: salida de la cuarentena sin red | A-04 |
| 6 | `quarantined_files` y `unmodeled_keys` en `IngestReport`; revisión en el piloto | `tests/PLAN.md` (CT-23), H-11 |
| 1, 6 | Crawler con HTTP simulado; el usuario lanza las descargas | decisión (`architect`) |
| 7 | Los agentes no imprimen datos crudos | H-08 |
| 8 | Valor mínimo en el criterio 1 del spike | decisión (`ml`) |
| 9, 10 | La key fuera del repo; temas pendientes del usuario | H-01, H-02, H-12 |

**2026-12-20 (W1-01b).** Origen: `docs/coordination/decisions.md`. Ajusta el ADR a lo ya programado en
`srl_ingestion` y `srl_data`. Sustituye a lo que la enmienda anterior decía sobre separar las entradas
inválidas de league.

| Sección | Cambio | Origen |
|---|---|---|
| 2, 3, 6 | La página de league va completa a `raw/` y se valida por entrada, también en apex | decisión (`ingestion`) |
| 6 | `quarantine/` solo recibe documentos de league rotos; `revalidate` ya no une entradas | la misma |
| 6 | El corte de 20 fallos se cuenta por tipo de documento | código de W2-05 |

**2026-12-20 (W1-01c).** Origen: `docs/coordination/decisions.md` y H-19.

| Sección | Cambio | Origen |
|---|---|---|
| 2, 3, 7 | `leaguePoints`, `wins` y `losses` en `REDACTED_KEYS` | decisión del usuario |
| 7, 10 | Cuándo se borra el crudo; las dos decisiones salen de "Pendiente del usuario" | decisión del usuario |
| 4, 6 | El crawler respeta la lista de personas excluidas | H-19 (ADR 0003 §5) |

**2026-12-23 (W1-01d).** Origen: el código de W2-05 (`a247c06`) y `docs/security/H-19-forget-revision.md`.

| Sección | Cambio | Origen |
|---|---|---|
| 6 | Una página de league sin entradas válidas ya no suma en `unreadable_files` | R-01 (`qa`), código de W2-05 |
| 6 | `invalid_league_entries` en `IngestReport`; no entra en el criterio de F1 | la misma |
| 6 | Docstring de `IngestReport`: `unmodeled_keys` se lee antes de pegar el informe | H-18 |
| 6 | Tabla `forgotten` en el SQLite | C2 (ADR 0003 §5) |

## Fuentes

Consultadas el 2026-12-18.

1. Riot, Developer Portal (límites, tipos de key, códigos, campos vacíos):
   <https://developer.riotgames.com/docs/portal>
2. Riot, referencia de match-v5, league-v4 y account-v1: <https://developer.riotgames.com/apis>
3. Riot, IDs cifrados por titular de key:
   <https://www.riotgames.com/en/DevRel/player-universally-unique-identifiers-and-a-new-security-layer>
4. HextechDocs, copia de la documentación antigua de Riot sobre cabeceras de límite. El portal actual
   ya no detalla el formato: <https://hextechdocs.dev/rate-limiting/>
5. Riot, política de League of Legends: <https://developer.riotgames.com/docs/lol>
6. Esquema OpenAPI de la comunidad. De ahí salen los campos de los eventos del timeline y las señales
   de conducta, que el portal no lista: <https://github.com/MingweiSamuel/riotapi-schema>
