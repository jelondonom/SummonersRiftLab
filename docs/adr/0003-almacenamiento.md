# ADR 0003 — Almacenamiento: Parquet, DuckDB y etapas

- Estado: aceptado (PR #7), enmendado el 2026-12-19, el 2026-12-20 y el 2026-12-23
- Fecha: 2026-12-19
- Tarea: W2-01, enmiendas W1-01b, W1-01c y W1-01d (cambios al final, en "Enmiendas")
- Depende de: ADR 0002 (formato crudo, `Patch`, privacidad)
- Afecta a: `data` (limpieza), `ml` (EDA y features), `ingestion` (Data Dragon)

## Contexto

`data` y `ml` van a trabajar a la vez. `ml` necesita saber qué tablas y columnas tendrá antes de que
existan los datos. Cinco hechos condicionan el diseño:

1. Los modelos se validan con **split temporal por parche**. El parche debe poder filtrarse y ordenarse.
   Como texto ordena mal: `16.10` queda antes que `16.9`.
2. Un archivo `.duckdb` abierto para escribir **bloquea a cualquier otro proceso**, incluso para leer.
   Un notebook abierto frenaría el pipeline. Comprobado en Windows con DuckDB 2.0.1.
3. En Windows **no se puede reemplazar un Parquet que otro programa tiene abierto**. Comprobado.
4. Data Dragon 16.24.1 trae `attackdamageperlevel = 0` en **sus 173 campeones**. No es fiable para el
   daño de ataque por nivel.
5. `matchId` es público: con él y la API de Riot se puede volver a saber quién jugó. Un seudónimo de
   jugador reduce el riesgo, pero **no vuelve anónimos** los datos.

## Opciones consideradas

| Tema | Opciones | Elegida y por qué |
|---|---|---|
| Dónde viven las tablas | A) un `.duckdb` · B) Parquet, con DuckDB en memoria encima · C) PostgreSQL | **B**. Varios procesos leen a la vez (punto 2). PostgreSQL queda para servir resultados |
| Clave de partición | A) `platform/patch/fecha` · B) `platform/patch_id` | **B**. Con 20 000 partidas, añadir fecha crea muchos archivos diminutos. La fecha es una columna |
| Cómo se escribe el parche | A) texto `16.9` · B) entero `1609` | **B** para partir y ordenar. El texto se guarda además, para mostrar |
| Recalcular | A) incremental · B) rehacer todo `clean/` | **B**. `clean/` es función pura de `raw/`. Sin estado no hay estado corrupto. Se revisa si tarda más de 30 min |
| Fila inválida | A) descartar la fila · B) descartar la partida entera | **B**. Una partida con 9 jugadores rompe las comparaciones por equipo |
| Seudónimo | A) ninguno · B) hash simple · C) HMAC con sal local · D) tabla de enteros | **C**. Estable entre ejecuciones y sin tabla que mantener. Un hash simple lo puede repetir quien tenga los PUUID |
| Data Dragon | A) `ingestion` · B) `data` · C) `ml` en el notebook | **A**. Es el único paquete que sale a la red |
| DataFrame | A) pandas · B) polars | **A**. Es lo que esperan scikit-learn, statsmodels y pyGAM. Lo pesado lo hace DuckDB |

## Decisión

### 1. Etapas y carpetas

```text
<SRL_DATA_DIR>/
  raw/  quarantine/  state/                              # ADR 0002; los escribe ingestion
  static/ddragon/1624/{champion,item,runesReforged}.json  # los escribe ingestion
  clean/
    _build.json
    matches/platform=la1/patch_id=1624/data.parquet
    participants/platform=la1/patch_id=1624/data.parquet
    frames/platform=la1/patch_id=1624/data.parquet
    events/platform=la1/patch_id=1624/data.parquet
    champions/patch_id=1624/data.parquet
    items/patch_id=1624/data.parquet
  rejected/clean.parquet
  features/<tabla>/platform=la1/patch_id=1624/data.parquet
  private/player_salt                                    # srl_data; no se copia ni se comparte
  private/forgotten.json                                 # srl_ingestion; personas excluidas (sección 5)
  reports/01_eda.xlsx                                    # para personas; ningún código lo lee
  published/patch_id=1624/                               # ADR 0004
```

| Etapa | Escribe | Lee | Contenido |
|---|---|---|---|
| `raw/`, `static/` | `srl_ingestion` | `srl_data` | Lo que envió Riot |
| `clean/`, `rejected/` | `srl_data` | `srl_features`, `srl_ml`, notebooks | Tipado, filtrado, con elo y sin PUUID |
| `private/player_salt` | `srl_data` | `srl_data` | Sal del seudónimo |
| `private/forgotten.json` | `srl_ingestion` | `srl_ingestion` | Personas excluidas (sección 5) |
| `features/` | `srl_features` | `srl_ml`, notebooks | Variables para modelos |
| `reports/` | notebooks de `ml` | personas | Tablas en `.xlsx` |
| `published/` | `srl_ml` | cargador de `srl_api` | Resultados agregados (ADR 0004) |

- Cada etapa solo lee de la anterior. Nadie escribe en la carpeta de otro. Única excepción: `forget`
  **borra** carpetas derivadas (sección 5).
- Un archivo por partición, llamado `data.parquet`, con compresión ZSTD.
- `platform` y `patch_id` salen de la ruta. **No** se repiten dentro del archivo.
- Todo cuelga de `data/`, que ya está ignorada por Git.
- En `reports/` hay un archivo por notebook, con su mismo nombre, y se sobrescribe en cada ejecución. Solo
  lleva **agregados**: nunca `match_id` ni `player_key`, porque un `.xlsx` se comparte con facilidad.

### 2. `patch_id`

`Patch` (ADR 0002) gana un entero: `mayor * 100 + menor`. `16.9` es `1609` y `16.10` es `1610`.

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

    @classmethod
    def from_id(cls, patch_id: int) -> Self:
        return cls(*divmod(patch_id, 100))

    @property
    def patch_id(self) -> int:
        return self.major * 100 + self.minor

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}"
```

El split temporal queda en una línea: `WHERE patch_id < 1623` para entrenar y `= 1624` para probar.

### 3. Tablas de `clean/`

`srl_data` las declara en pandera y las documenta en `docs/data-dictionary.md`. "Nulo" indica si la
columna admite nulos. Las columnas de partición no se repiten aquí.

**`matches`** — una fila por partida. Clave: `match_id`.

| Columna | Tipo | Nulo | Nota |
|---|---|---|---|
| `match_id` | string | no | `LA1_…` |
| `patch` | string | no | `16.24`, para mostrar |
| `game_version` | string | no | completo, para detectar hotfixes |
| `queue_id` | int16 | no | 420 o 440 |
| `started_at` | timestamp UTC | no | |
| `duration_s` | int32 | no | |
| `ingested_at` | timestamp UTC | no | `fetched_at` del crudo |

**`participants`** — diez filas por partida. Clave: `match_id`, `participant_id`.

| Columna | Tipo | Nulo | Nota |
|---|---|---|---|
| `match_id`, `participant_id` | string, int8 | no | 1..10 |
| `player_key` | string | no | seudónimo, sección 5 |
| `team_id` | int16 | no | 100 o 200 |
| `champion_id` | int32 | no | une con `champions` |
| `role` | string | **sí** | `TOP`, `JUNGLE`, `MIDDLE`, `BOTTOM`, `UTILITY`. Nulo si Riot no lo asignó |
| `win` | bool | no | |
| `tier` | string | **sí** | `EMERALD`, `DIAMOND`, `MASTER`… Nulo si no se conoce |
| `tier_gap_days` | float32 | **sí** | días entre la partida y la foto de league-v4 |
| `champ_level`, `champ_experience` | int16, int32 | no | **final** |
| `kills`, `deaths`, `assists` | int16 | no | **final** |
| `gold_earned`, `damage_to_champions` | int32 | no | **final** |
| `minions_killed`, `jungle_minions_killed` | int16 | no | **final** |
| `item0` … `item6` | int32 | no | **final**; 0 es casilla vacía |
| `perk_ids` | list<int32> | no | runas elegidas, en el orden de Riot: árbol primario y luego secundario. Vacía si Riot no las envió |
| `primary_style`, `sub_style` | int32 | no | árboles de runas; 0 si Riot no los envió |
| `stat_offense`, `stat_flex`, `stat_defense` | int32 | no | fragmentos; 0 si Riot no los envió |

Sobre las runas:

- Salen de `perks` (ADR 0002 §2). `primary_style` y `sub_style` se eligen por la `description` de Riot
  (`primaryStyle`, `subStyle`), no por la posición en la lista.
- Son IDs, no valores. Data Dragon trae el nombre de cada runa en `runesReforged.json`, pero lo que suma
  solo está en texto, y los fragmentos no están. `ml` mantiene esa tabla a mano, por parche.
- Se eligen antes de empezar, así que **sí** pueden entrar en modelos por minuto (sección 8).
- Para buscar una runa: `list_contains(perk_ids, 8451)`.

**`frames`** — una fila por partida, jugador y frame. Clave: `match_id`, `participant_id`, `frame_index`.

| Columna | Tipo | Nulo | Nota |
|---|---|---|---|
| `match_id`, `participant_id` | string, int8 | no | |
| `frame_index` | int16 | no | 0, 1, 2… Es el **minuto** si `is_final` es falso |
| `is_final` | bool | no | el último frame cae al terminar la partida, no en un minuto exacto |
| `timestamp_ms` | int32 | no | |
| `total_gold`, `current_gold`, `xp` | int32 | no | |
| `level` | int8 | no | |
| `minions_killed`, `jungle_minions_killed`, `cs` | int16 | no | `cs` es la suma de las otras dos |
| `damage_to_champions` | int32 | no | |
| `ability_power`, `armor`, `attack_damage`, `attack_speed`, `health_max`, `magic_resist` | int32 | no | para spikes y stacks |

Las curvas por minuto filtran `NOT is_final`. Si no, mezclan el minuto 30 con el 30:40.

**`events`** — una fila por evento. Clave: `match_id`, `event_index`.

| Columna | Tipo | Nulo | Nota |
|---|---|---|---|
| `match_id`, `event_index` | string, int32 | no | orden dentro de la partida |
| `timestamp_ms` | int32 | no | |
| `type` | string | no | ver lista |
| `participant_id`, `killer_id`, `victim_id` | int8 | **sí** | |
| `assist_ids` | list<int8> | **sí** | |
| `item_id`, `before_id`, `after_id` | int32 | **sí** | |
| `level`, `skill_slot` | int8 | **sí** | |
| `team_id` | int16 | **sí** | equipo que **se beneficia**, unificado entre tipos |
| `monster_type`, `monster_sub_type`, `building_type`, `tower_type` | string | **sí** | |

Tipos que se guardan: `ITEM_PURCHASED`, `ITEM_SOLD`, `ITEM_DESTROYED`, `ITEM_UNDO`, `LEVEL_UP`,
`SKILL_LEVEL_UP`, `CHAMPION_KILL`, `ELITE_MONSTER_KILL`, `BUILDING_KILL`. Añadir otro es cambiar una
constante y reconstruir; no exige un ADR.

Ojo con `team_id`: en `BUILDING_KILL`, Riot envía el equipo **dueño** del edificio. `srl_data` lo
invierte para que siempre signifique lo mismo. Debe tener un test.

**`champions`** e **`items`** — una fila por parche y elemento. Solo parten por `patch_id`.

| Tabla | Columnas |
|---|---|
| `champions` | `champion_id`, `champion_key` (`MonkeyKing`), `name` (es_MX), `tags`, y base y crecimiento por nivel de vida, armadura, resistencia mágica, daño de ataque y velocidad de ataque |
| `items` | `item_id`, `name`, `gold_total`, `on_summoners_rift`, `builds_from`, `builds_into` y los valores planos de vida, AP, AD, armadura y resistencia mágica |

- Se une siempre por `champion_id`, nunca por nombre.
- El crecimiento de daño de ataque se guarda **nulo** cuando Data Dragon trae 0 en todos los campeones
  (punto 4). Un 0 falso daría conclusiones falsas. Afecta al spike de stacks en Senna.
- Qué ítem cuenta como "completo" es criterio de `ml`. Aquí solo van los datos para decidirlo.

### 4. Reglas de limpieza

Hay dos salidas distintas, y las dos quedan en `rejected/clean.parquet` con `match_id`, `platform`,
`patch_id`, `kind`, `rule` y `detail`:

| `kind` | Qué es | Reglas |
|---|---|---|
| `discarded` | Normal: la partida no sirve para el análisis | remake, partida abortada, cola distinta de 420/440, falta match o timeline |
| `invalid` | Anormal: los datos están mal | no cumple pandera (tipos, nulos o rangos), no hay 10 participantes, claves repetidas |

- Siempre sale **la partida entera** de las cuatro tablas.
- Si más del **1 %** de las partidas es `invalid`, el proceso falla: hay un error nuestro o un cambio de
  Riot. El umbral se revisa con el piloto de 200.
- Un rol vacío **no** descarta la partida. Queda nulo y quien lo necesite filtra.
- `rejected/` es distinto de `quarantine/`. Esta última es de `ingestion`, y su crawler la consulta para
  no volver a descargar.

**Elo.** Cada participante toma el `tier` de la foto de league-v4 más cercana de su misma plataforma y
cola, con un máximo de **14 días** de diferencia. Si no hay, queda nulo. Dos límites que hay que
mostrar junto a los resultados:

- Es el elo al hacer la foto, no al jugar.
- Solo se conoce a quien está en las fotos, que cubren Emerald+. Quien está por debajo queda nulo.

No se calcula un elo medio de la partida: se parecería demasiado a estimar un MMR.

### 5. Seudónimo de jugador

```python
# srl_data/players.py
from pathlib import Path


def load_or_create_salt(data_dir: Path) -> bytes:
    """Lee `private/player_salt`. Si no existe, crea 32 bytes aleatorios."""
    ...


def player_key(puuid: str, salt: bytes) -> str:
    """HMAC-SHA256 del PUUID, primeros 16 caracteres hexadecimales."""
    ...
```

Para qué sirve, y nada más:

1. Que un mismo jugador no esté a la vez en entrenamiento y prueba.
2. Contar **jugadores distintos** por agregado (mínimo de muestra del ADR 0004).

Reglas:

- El Parquet es **seudónimo, no anónimo** (punto 5). Se trata como dato personal: no se publica, no
  se comparte y no sale de la carpeta de datos.
- `player_key` y `match_id` nunca llegan a PostgreSQL, a la API ni a la web.
- Ninguna función acepta `player_key` para devolver las partidas de una persona. Es la misma regla que
  el ADR 0002 fija para el PUUID.
- La sal no va a Git, ni a logs, ni a otra máquina. Si se pierde, se reconstruye `clean/` y cambian todas
  las claves. No se pierde nada más.
- Para borrar a alguien se usa la orden `forget`. Borrar sus partidas de `raw/` a mano **no basta**: el
  crawler las vuelve a descargar (H-19).

#### Borrado de una persona: `forget`

Una orden de `srl_ingestion`. La ejecuta **el usuario**, en el clon que tiene la key:

```bash
python -m srl_ingestion forget
```

1. **Pide el Riot ID por teclado**, no como argumento: un argumento queda en el historial de la consola.
   Obtiene el PUUID con account-v1, una sola llamada. Ninguno de los dos se escribe en logs ni en disco.
2. Si Riot no encuentra la cuenta, avisa y no cambia nada: la persona pudo cambiar de nombre. Hay que
   pedirle su Riot ID actual.
3. Borra y muestra solo conteos. Después se ejecuta `build_clean` y se recalculan las features.

```python
# srl_ingestion/forget.py
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ForgetReport:
    """Solo conteos. No se pega en un PR: revela que alguien pidió el borrado."""

    matches: int  # partidas borradas enteras
    league_entries: int  # entradas quitadas de las fotos de league
    unreadable: int  # archivos dañados, borrados por no poder comprobarse


def forget(data_dir: Path, puuid: str) -> ForgetReport:
    """Borra a una persona y la excluye para siempre. No usa la red. Repetible."""
    ...
```

**Qué hace, en este orden:**

| Paso | Dónde | Acción |
|---|---|---|
| 1 | `private/forgotten.json` | Añade el HMAC del PUUID y después anota en el SQLite cuántas personas hay. Va primero: si se corta, la persona ya está excluida |
| 2 | `clean/`, `rejected/`, `features/` | Borra las carpetas enteras, empezando por `clean/_build.json` |
| 3 | `state/ingestion.sqlite` | Borra sus filas de `player_scan`, con `PRAGMA secure_delete=ON`. Sin él, SQLite puede dejar el texto en el archivo |
| 4 | `raw/` y `quarantine/` | Borra `match` y `timeline` de sus partidas, y quita su entrada de cada foto de league conservando `fetched_at` |

- Busca el PUUID en **todo el texto** del documento, no solo en los campos conocidos. Un documento de
  league roto que lo contenga se borra entero.
- Borra los `.tmp` y los archivos que no se pueden descomprimir: no hay forma de saber a quién contienen.
- Abre el SQLite en modo exclusivo **antes del paso 1**: si `crawl` o `revalidate` están en marcha, falla
  sin cambiar nada. Un crawler en marcha no vería la lista nueva. Hay que cerrar los notebooks: si Windows
  no deja borrar un archivo, la orden falla y dice cuál es.
- Si se corta, se repite con la misma persona. El resultado es el mismo.

**Cómo se evita que vuelva.** `forgotten.json` guarda una sal propia y la lista de HMAC-SHA256 completos:

```json
{"salt": "<64 hex>", "players": ["<64 hex>"]}
```

- Todo lo que escribe en `raw/` o `quarantine/` (`crawl` y `revalidate`) pasa antes por esta lista:
  - **Fotos de league**: se quita la entrada de la persona. Por eso tampoco se buscan sus partidas. Si la
    foto está rota, o la persona aparece fuera de las entradas, no se guarda la foto.
  - **`match` y `timeline`**, rotos o no: si aparece en uno de los dos, no queda ninguno en disco y el ID
    sale de la cola.
  - `revalidate` borra de `quarantine/` lo que la contenga, en vez de pasarlo a `raw/`.
- Es necesario mirar **el contenido**. La persona sigue jugando, y sus partidas nuevas llegan también a
  través de los otros nueve jugadores.
- **Se mira todo el documento (C1)**, sobre incluido, no solo los campos conocidos: el PUUID puede llegar
  en `metadata.participants`, en un campo nuevo o como clave de un mapa.
  - En cada cadena y cada clave, a cualquier profundidad, se toma cada tramo de caracteres `[A-Za-z0-9_-]`
    seguidos que mida de 60 a 90: `(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{60,90}(?![A-Za-z0-9_-])`. Se calcula
    su HMAC y se busca en la lista.
  - Así también se ve un PUUID dentro de un texto más largo, como una URL. Una partida tiene unos veinte
    tramos: el coste es despreciable.
  - Un PUUID pegado a otros de esos caracteres (`puuid_<PUUID>`) no se ve. No se conoce ningún campo así.
- Lo descartado no se cuenta en `CrawlReport` ni en `RevalidateReport`: delataría que alguien pidió el
  borrado.
- **No se marcan sus partidas como `skipped`**, como proponía H-19. Esa lista delataría a la persona: basta
  con buscar quién se repite en todas. El coste es repetir alguna petición si otro jugador trae el mismo ID.
- La sal es distinta de `player_salt`, que se puede perder sin consecuencias. Esta **no**: sin ella se
  pierde la exclusión.
- Si el archivo existe y está dañado, `crawl`, `revalidate` y `forget` **no arrancan**. Nunca se trata como
  una lista vacía.
- **Si el archivo falta (C2), `crawl` y `revalidate` tampoco.** `forget` anota en el SQLite (tabla
  `forgotten`, ADR 0002 §6) cuántas personas tiene la lista, y nunca baja esa cifra. Al arrancar, `crawl` y
  `revalidate` la comparan con el archivo:
  - Falta, y el SQLite dice que había alguna persona: no arrancan.
  - Tiene menos personas que el SQLite: no arrancan.
  - Tiene más, por ejemplo porque se borró el SQLite: anotan la cifra del archivo y siguen.
- En los dos casos el mensaje dice cómo salir: restaurar el archivo de una copia o, si no la hay, quitar el
  dañado y repetir `forget` por cada petición.
- Guardar el HMAC es imprescindible para cumplir la petición. No sirve para saber quién es, salvo que ya se
  tenga su PUUID.

**Qué no se borra, y por qué:**

| Dónde | Motivo |
|---|---|
| `published/`, PostgreSQL, `reports/` | Solo agregados, sin filas de jugadores. La siguiente publicación ya no cuenta a la persona |
| Modelos en MLflow | No guardan filas. El siguiente entrenamiento ya no la incluye |

**Límites que el usuario debe conocer:**

- **Copias.** La orden solo ve su carpeta de datos. Las copias de `clean/` que usan los agentes se borran a
  mano. Al restaurar una copia de `raw/`, o de la carpeta entera, hay que repetir `forget` por cada
  petición: si la copia trae también un SQLite antiguo, nada avisa de que falta alguien.

**Peticiones de borrado y cambio de titular de key (C3).** El proyecto no guarda Riot IDs, así que la lista
de personas está fuera de él:

- El usuario conserva cada petición **donde llegó** (correo o formulario), fuera del repo y de la carpeta de
  datos.
- Con otra key los PUUID cambian y `forgotten.json` deja de servir (ADR 0002, punto 3 del contexto). La
  carpeta nueva empieza sin exclusiones: quien tenga la key nueva necesita las peticiones y ejecuta `forget`
  por cada una **antes del primer `crawl`**.
- Si un Riot ID ya no existe, `forget` avisa y no cambia nada. Se pide el actual a la persona por la misma
  vía. La petición queda pendiente; al completarla, `forget` borra también lo descargado mientras tanto.
- Las mismas peticiones sirven para rehacer la lista si se pierde `forgotten.json` (C2).

### 6. Data Dragon

Lo descarga **`srl_ingestion`**, con un comando propio. `srl_data` lo convierte en `champions` e `items`.

```python
# srl_ingestion/static_data.py
from collections.abc import Collection
from pathlib import Path

import httpx
from srl_schemas.patch import Patch

STATIC_FILES = ("champion.json", "item.json", "runesReforged.json")


async def fetch_static(
    data_dir: Path,
    patches: Collection[Patch],
    *,
    transport: httpx.AsyncBaseTransport | None = None,  # tests: httpx.MockTransport
) -> list[Path]:
    """Guarda cada archivo en `static/ddragon/<patch_id>/`. Omite los que ya existen."""
    ...
```

- Es un cliente HTTP **aparte** de `RiotClient`. Data Dragon no usa key, y la key no debe enviarse a
  otro dominio.
- La versión sale de `https://ddragon.leagueoflegends.com/api/versions.json`: la más reciente con ese
  mismo parche. Riot lo recomienda así [1].
- Idioma `es_MX`, el que usa el cliente de LAN [2].
- Los archivos se guardan tal como llegan, con escritura atómica. Un parche cerrado no cambia.
- Riot avisa de que Data Dragon puede tardar tras un parche [1]. Si falta la versión, el comando lo
  dice y sigue con los demás. `build_clean` falla si hay partidas de un parche sin sus estáticos.

### 7. API pública de `srl_data`

```python
# srl_data/layout.py
from enum import StrEnum
from pathlib import Path

from srl_schemas.platform import Platform


class Stage(StrEnum):
    CLEAN = "clean"
    FEATURES = "features"


class CleanTable(StrEnum):
    MATCHES = "matches"
    PARTICIPANTS = "participants"
    FRAMES = "frames"
    EVENTS = "events"
    CHAMPIONS = "champions"
    ITEMS = "items"


def partition_path(
    data_dir: Path, stage: Stage, table: str, patch_id: int, platform: Platform | None = None
) -> Path:
    """Ruta de `data.parquet`. Sin `platform` para `champions` e `items`."""
    ...
```

```python
# srl_data/build.py
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class BuildReport:
    """Solo conteos: se puede pegar en un PR."""

    build_id: str
    matches_read: int
    matches_kept: int
    discarded: Mapping[str, int]  # regla -> partidas
    invalid: Mapping[str, int]  # regla -> partidas
    rows: Mapping[str, int]  # tabla -> filas


def build_clean(data_dir: Path) -> BuildReport:
    """Rehace `clean/` desde `raw/` y `static/`. Mismo crudo, mismo resultado."""
    ...
```

```python
# srl_data/store.py
from pathlib import Path

import duckdb
import pandas as pd
import pandera.pandas as pa


class CleanNotReadyError(RuntimeError):
    """`clean/` no existe o quedó a medias: hay que ejecutar `build_clean`."""


def connect(data_dir: Path) -> duckdb.DuckDBPyConnection:
    """DuckDB en memoria con una vista por tabla: `clean.frames`, `features.<tabla>`."""
    ...


def write_features(
    data_dir: Path, table: str, frame: pd.DataFrame, schema: pa.DataFrameSchema
) -> None:
    """Valida y reemplaza la tabla entera. `frame` trae `platform` y `patch_id`."""
    ...
```

```python
# srl_data/testing.py
from pathlib import Path


def make_sample(data_dir: Path, *, matches: int = 20, seed: int = 0) -> None:
    """Crea un `clean/` sintético y válido, con dos plataformas y dos parches."""
    ...
```

Uso desde `ml`:

```sql
SELECT p.champion_id, f.frame_index AS minute, quantile_cont(f.total_gold, 0.5) AS p50
FROM clean.frames f
JOIN clean.participants p USING (match_id, participant_id, platform, patch_id)
WHERE NOT f.is_final AND f.patch_id < 1623
GROUP BY ALL
```

**Nunca se lee un `clean/` a medias.** `build_clean` borra `_build.json` al empezar y lo escribe al final,
con `build_id`, fecha y conteos. Si falta, `connect` lanza `CleanNotReadyError`.

**Features obsoletas.** `write_features` guarda junto a la tabla el `build_id` de origen. Si ya no
coincide con `clean/`, `connect` no crea esa vista y avisa en el log.

**Windows.** Si un notebook tiene un Parquet abierto, el reemplazo falla (punto 3). `build_clean` debe
decir qué archivo es y pedir que se cierre. Basta con repetir el comando.

**Memoria.** `build_clean` procesa una partición cada vez. Primero lee los `match` para saber el parche
de cada partida; después, los `timeline` de cada partición, por lotes.

### 8. Reglas para `features/`

Las tablas las decide y documenta `ml`. Este ADR solo fija cuatro condiciones:

1. Se escriben con `write_features`, con su esquema pandera.
2. El diccionario dice qué representa una fila y cuál es su clave.
3. **Sin fugas**: una variable del minuto `t` solo usa frames y eventos hasta `t`. Las columnas marcadas
   como **final** en `participants` no entran en modelos por minuto.
4. Sin `player_key`, salvo en la tabla que arma los grupos de validación.

### 9. Reparto para trabajar en paralelo

| Quién | Primero | Después |
|---|---|---|
| `data` | `Patch.patch_id`, esquemas pandera, `layout`, `connect`, `make_sample` (un PR pequeño) | `build_clean` |
| `ml` | EDA y features contra `make_sample` | Repetir con datos reales, sin cambiar código |
| `ingestion` | Crawler (ADR 0002) | `fetch_static` |

`ml` solo espera el primer PR de `data`. Hasta entonces puede escribir consultas con las tablas de la
sección 3.

## Peso estimado

`frames` ocupa unos **6 MB por cada 1 000 partidas** en una prueba sintética: ~120 MB para 20 000. Los
datos reales comprimirán distinto. `events` no se ha medido. Las cifras reales salen del piloto.

## Cumplimiento de la política de Riot

- Solo partidas terminadas. Nada en vivo.
- No hay tabla de jugadores, ni win rate por jugador, ni elo estimado. El tier oficial solo segmenta.
- Sin PUUID ni nombres desde `clean/` en adelante. Nada de esto se publica.

## Consecuencias

**A favor**

- `data` y `ml` trabajan a la vez contra las mismas tablas.
- Filtrar por parche lee solo los archivos necesarios. Comprobado: DuckDB abrió 2 de 3.
- Cualquier error se arregla borrando `clean/` y reconstruyendo.

**En contra**

- Rehacer todo será más lento cuando crezcan los datos.
- Cambiar una columna de `clean/` obliga a avisar a `ml` y a reconstruir `features/`.
- Parte de las partidas no tendrá elo conocido. Segmentar por elo reduce la muestra.

**Dependencias nuevas** (las añade el gerente):

- `srl-data`: `duckdb`, `pandas`, `pyarrow`, `pandera[pandas]`.
- Desarrollo: `pandas-stubs`, para `mypy --strict`.

## Fuera de este ADR

Qué features calcular (`ml`), publicación a PostgreSQL y contrato de la API (ADR 0004).

## Enmiendas

**2026-12-19 (W1-01b).**

| Sección | Cambio | Origen |
|---|---|---|
| 1 | Carpeta `reports/` y sus reglas; `published/` aparece en el árbol | gerente; `notebooks/01_eda.ipynb` ya la usa |
| 3 | Runas en `participants`: `perk_ids`, estilos y fragmentos | gerente, a petición de `data` y `ml` |

**2026-12-20 (W1-01c).**

| Sección | Cambio | Origen |
|---|---|---|
| 5 | Orden `forget` y lista de personas excluidas | H-19, decisión del usuario de borrar a petición |
| 1 | `private/forgotten.json`; `forget` puede borrar carpetas derivadas | la misma |

**2026-12-23 (W1-01d).** Origen: `docs/security/H-19-forget-revision.md`, condiciones C1 a C3.

| Sección | Cambio | Origen |
|---|---|---|
| 5 | El filtro mira cada cadena y cada clave del documento; qué se descarta de cada tipo y en `revalidate` | C1 |
| 5 | `forget` anota cuántas personas hay y nunca baja la cifra; sin el archivo, o con menos, `crawl` y `revalidate` no arrancan | C2 |
| 5 | `forget` toma el candado del SQLite antes del paso 1 y no arranca con el archivo dañado | C2 |
| 5 | Las peticiones se guardan donde llegaron; procedimiento del cambio de key; Riot ID que ya no existe | C3 |
| 5 | Lo descartado no se cuenta en los informes | `architect`, mismo motivo que `ForgetReport` |

## Fuentes

Consultadas el 2026-12-19.

1. Riot, Data Dragon, versiones por parche: <https://developer.riotgames.com/docs/lol>
2. Configuración de LAN en Data Dragon: <https://ddragon.leagueoflegends.com/realms/lan.json>
