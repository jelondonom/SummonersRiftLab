# Ingesta (`srl_ingestion`)

Dueño: `ingestion`. Contratos: ADR 0002 §3 y §6, ADR 0003 §6, `docs/coordination/decisions.md`.
Estado: **construido con HTTP simulado**. Nunca ha hablado con Riot: eso lo prueba el piloto.

## Uso

Desde la raíz del clon que tiene la key (H-01). La key la lee solo `RiotSettings` desde `.env`.

```powershell
uv run python -m srl_ingestion crawl --max-matches 200 --max-pages 1   # piloto
uv run python -m srl_ingestion static                                  # Data Dragon
uv run python -m srl_ingestion verify                                  # conteos
uv run python -m srl_ingestion revalidate                              # tras corregir un modelo
```

| Opción | Uso |
|---|---|
| `--data-dir` | Por defecto, la variable de entorno `SRL_DATA_DIR` o `data/` en la carpeta actual |
| `--max-matches` | **Total** de partidas completas en disco, no las de esta ejecución |
| `--max-pages` | Páginas de league por división. Sin él se descarga la escalera entera antes de la primera partida |
| `--since` | `AAAA-MM-DD`. Por defecto, hace 14 días: el elo de una foto no vale para más (ADR 0003) |
| `--platform`, `--queue` | `la1 la2` y `solo flex`. Por defecto, todo |

`SRL_DATA_DIR` se lee del entorno, **no** del `.env`: `$env:SRL_DATA_DIR = "C:/srl-data"`.

Código de salida `2`: hay que mirar algo antes de reanudar (key, límite, formato, disco u otro
proceso abierto). `130`: cortado con Ctrl+C.

## Módulos

| Archivo | Hace |
|---|---|
| `__main__.py` | Línea de comandos. Único sitio que lee `SRL_DATA_DIR` |
| `state.py` | SQLite `state/ingestion.sqlite` |
| `validation.py` | Valida con `RawRecord[...]` y describe errores sin datos |
| `storage.py` | Redacta y escribe en `raw/` o `quarantine/` |
| `players.py` | league-v4: fotos de Emerald+ |
| `crawler.py` | PUUID → IDs → `match` + `timeline` |
| `static_data.py` | Data Dragon (cliente HTTP aparte, sin key) |
| `verify.py` | `verify_raw` |
| `revalidate.py` | Salida de la cuarentena, sin red |

## Flujo

1. **Jugadores.** Por cola y plataforma: Master, Grandmaster, Challenger; luego Emerald y Diamond
   (I–IV) hasta una página vacía. Cada respuesta es una foto con fecha; la del día se relee.
2. **IDs.** Por jugador, alternando LAN y LAS: primero los nunca buscados, mezclados por hash.
3. **Partidas.** Tras cada búsqueda, hasta 10 pendientes, las más recientes primero. Así un piloto
   corto reparte la muestra entre muchos jugadores.

Una ejecución recorre a cada jugador una vez. Para seguir, se vuelve a lanzar.

## Reglas

- El archivo en disco es el checkpoint: en `raw/` o `quarantine/`, no se vuelve a pedir.
- Borrar el SQLite solo repite búsquedas. También es la forma de ampliar `--since` hacia atrás.
- league-v4: la página entera va a `raw/` si es una lista; se valida **entrada por entrada** y
  `srl_data` debe hacer lo mismo. A `quarantine/` solo va un documento roto.
- 20 documentos seguidos sin validar **del mismo tipo** detienen el crawler.
- Un documento que no se puede guardar (texto mal formado) no se vuelve a pedir si es una partida;
  una página de league se salta.
- Los logs llevan conteos, método, estado y ruta del campo. Nunca PUUID, nombres ni IDs de partida.

| Error de Riot | Acción |
|---|---|
| 401, 403 | Detener |
| 429 agotado | Detener y reanudar más tarde |
| 404 u otro 4xx | La partida no se vuelve a pedir; el jugador no se anota |
| 5xx, timeout, red | Queda pendiente para la próxima ejecución |

## Piloto

- **Leer `unmodeled_keys` antes de pegar el informe** (H-18): son nombres que envía Riot. Un campo
  personal nuevo se añade a `REDACTED_KEYS` y se borra lo descargado (H-11).
- `invalid_league_entries` alto: Riot cambió el formato de league.
- `fields_never_seen` debe estar vacío.
- No lanzar antes de que `REDACTED_KEYS` incluya `leaguePoints`, `wins` y `losses`.
- Medir el peso en disco.
- Sin red, el crawler no se detiene solo: deja todo pendiente. Cortar con Ctrl+C.
