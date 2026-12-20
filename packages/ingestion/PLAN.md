# Plan del crawler (W2-05)

Dueño: `ingestion`. Contratos: ADR 0002 §3 y §6, ADR 0003 §6, `docs/coordination/decisions.md`.
Estado: **plan**. No hay código del crawler todavía: espera a `srl_schemas` (W1-02).

## Módulos

| Archivo en `srl_ingestion/` | Hace |
|---|---|
| `__main__.py` | Punto de entrada. Único sitio que lee `SRL_DATA_DIR` |
| `state.py` | SQLite `state/ingestion.sqlite` |
| `storage.py` | Redacta, valida y escribe en `raw/` o `quarantine/` |
| `players.py` | league-v4: fotos de Emerald+ |
| `crawler.py` | PUUID → IDs → `match` + `timeline` |
| `static_data.py` | Data Dragon (cliente HTTP aparte, sin key) |
| `verify.py` | `verify_raw`: conteos sobre los archivos |

## Flujo

1. **Jugadores.** Por cada plataforma y cola: Master, Grandmaster, Challenger; luego Emerald y
   Diamond (I–IV), página a página hasta una lista vacía. Cada respuesta se guarda como foto con
   fecha (`2026-12-19_RANKED_SOLO_5x5_EMERALD_II_p0001`). Si la foto del día existe, se relee.
2. **IDs.** Por jugador: `get_match_ids` con `start_time = scanned_until`, sumando 100 a `start`
   hasta recibir menos de 100. IDs y `scanned_until` (hora de inicio de la búsqueda − 2 h) se
   guardan en la misma transacción. Se descartan los IDs sin prefijo `LA1_` / `LA2_`.
3. **Partidas.** Por cada ID pendiente: pide `match` y `timeline` solo si su archivo no está en
   `raw/` ni en `quarantine/`.

Los pasos 2 y 3 se alternan por jugador y entre LAN y LAS. Así un piloto corto trae ambas
plataformas y la cola de pendientes no crece sin límite. Las llamadas van una tras otra: el límite
de 100 cada 2 min no da para más.

## Estado

| Tabla | Columnas | Clave primaria |
|---|---|---|
| `player_scan` | `platform`, `queue`, `puuid`, `scanned_until` | (`platform`, `queue`, `puuid`) |
| `match_queue` | `match_id`, `status` (`pending` / `skipped`), `reason` | `match_id` |

- Modo exclusivo (`PRAGMA locking_mode=EXCLUSIVE`): un segundo crawler falla al arrancar.
- El archivo en disco es el checkpoint de las partidas. Borrar el SQLite solo repite búsquedas.

## Guardar un documento

1. `redact()` sobre el JSON.
2. Validar **siempre** con `RawRecord[Modelo]` (H-06).
3. `dump_raw` → archivo `.tmp` en la misma carpeta → `os.replace`.
4. Raíz: `<data_dir>/raw` si valida, `<data_dir>/quarantine` si no.

En league-v4 se valida entrada por entrada: a `raw/` van las válidas y a `quarantine/` las demás.

## Errores

| Caso | Acción |
|---|---|
| `RiotAuthError` | Detener. Insistir arriesga la key |
| `RiotRateLimitError` | Detener. Se reanuda más tarde |
| `RiotNotFoundError` | `skipped` y seguir |
| `RiotRequestError` | Omitir, registrar y seguir |
| `RiotUnavailableError` (incluye 5xx y timeout) | Dejar pendiente y seguir |
| 20 fallos de validación seguidos | Detener: Riot cambió el formato |

Los logs llevan conteos, método, estado y ruta del campo que falló. Nunca PUUID, nombres, IDs de
partida ni el error de Pydantic completo (tampoco `errors()`).

## Opciones de línea de comandos

| Opción | Uso |
|---|---|
| `--data-dir` | Por defecto, `SRL_DATA_DIR` o `data/` |
| `--max-matches` | Piloto de 200 |
| `--since` | Fecha mínima, para limitar a los parches elegidos |

La key la lee `RiotSettings` desde el `.env` del clon que ejecuta (H-01). El crawler no la toca.

## Pasos de construcción

1. `srl_riot_client.routing` importa `Platform` de `srl_schemas.platform`.
2. `state.py` y `storage.py`, con tests en `tmp_path`.
3. `players.py` y `crawler.py`, con `httpx.MockTransport`.
4. `static_data.py` (necesita `httpx` declarado en `srl-ingestion`).
5. `verify.py`.

## Pruebas

| Caso | Esperado |
|---|---|
| Cortar y reanudar | cada `match` y `timeline` se pide una sola vez (CT-21) |
| Hay `match` sin `timeline` | solo se pide el `timeline` |
| Mismo jugador en SOLO y FLEX | `scanned_until` independiente (CT-22) |
| Valor canario en un documento inválido | no aparece en logs ni en el traceback |
| Redacción | ninguna clave de `REDACTED_KEYS` llega a disco |
| `verify_raw` | cuenta duplicados, incompletas, ilegibles y cuarentena (CT-23) |

## Pendiente para el piloto

- Listar las **claves** (no los valores) que Riot envía y los modelos no tienen (H-11).
- Medir el peso en disco.
- Revisar si conviene detenerse tras muchos `RiotUnavailableError` seguidos (p. ej. sin red).
