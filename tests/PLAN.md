# Estrategia de pruebas (W1-05)

Dueño: `qa`. Contratos de referencia: ADR 0002, aceptado y enmendado (si cambia, cambia este plan).

## Niveles

| Nivel | Dónde | Dueño | Qué prueba |
|---|---|---|---|
| Unitarias | `packages/*/tests`, `services/*/tests` | cada agente (`qa` añade casos) | lógica de un paquete |
| Contrato | `tests/contract/` | `qa` | lo que un paquete produce, el siguiente lo acepta |
| E2E | `tests/e2e/` | `qa` | publish → cargador → API en Docker → web |
| Infra | `.github/workflows/ci.yml` | `qa` | `docker compose config` |
| Web | `apps/web/tests`, `apps/web/e2e` | `frontend` | Vitest, Playwright y axe; `qa` los corre en CI |

## Reglas

- Sin red: `httpx.MockTransport`. Ningún test toca Riot ni necesita la key o un `.env`.
- Sin esperas reales: reloj y `sleep` inyectados.
- Disco: solo `tmp_path`. Rutas con `pathlib`.
- Fixtures sintéticos, con PUUID inventados. Nunca datos de jugadores reales.
- Async con el plugin de `anyio`; propiedades con `hypothesis`. Sin dependencias nuevas.
- Cada bug: primero el test que lo reproduce.

## Contrato ingestion → data

`srl_ingestion` y `srl_data` no se importan: se hablan por archivos en `raw/`. El test hace de
productor y de consumidor con las funciones de `srl_schemas.raw`:

```text
RiotClient(MockTransport) -> redact -> RawRecord -> dump_raw -> raw_path
                                                                   |
                     modelo de srl_schemas <- load_raw <- bytes en tmp_path
```

En `tests/contract/`: `conftest.py` (payloads en camelCase, como los manda Riot, y las funciones
de productor y consumidor), `test_raw_pipeline.py`, `test_redaction.py`, `test_paths.py`,
`test_client.py`, `test_boundaries.py` y
`test_crawler_to_data.py`.

Estado (W3-07b): **CT-01 a CT-24 escritos**. CT-18 a CT-23 usan el crawler y `build_clean` reales:
entre los dos solo hay una carpeta.

Los payloads son la otra mitad del contrato. Un campo nuevo en un modelo no rompe los tests; un
alias mal escrito, un campo eliminado o un obligatorio nuevo, sí.

### Schemas (hechos)

| ID | Caso | Esperado |
|---|---|---|
| CT-01 | `match` ida y vuelta por `dump_raw` / `load_raw` | mismo contenido; campos `snake_case` |
| CT-02 | `timeline` ida y vuelta, 10 participantes | claves de `participant_frames` son `int` 1..10 |
| CT-03 | `league_entries` (lista, también vacía) y `league_apex` | validan |
| CT-04 | Cada valor de `RawKind` tiene modelo y test | un `RawKind` nuevo sin test falla |
| CT-05 | Campos nuevos y `type` de evento desconocido | se ignoran al validar y siguen en el crudo |
| CT-06 | Contadores omitidos | valen 0 |
| CT-07 | Cada campo obligatorio ausente (parametrizado) | `ValidationError` |
| CT-08 | `redact` sobre JSON anidado arbitrario (hypothesis) | sin `REDACTED_KEYS`, idempotente, no muta la entrada, conserva el resto |
| CT-09 | Ningún alias de los modelos que se guardan está en `REDACTED_KEYS` (`Account` no se guarda) | redactar nunca rompe la validación |
| CT-10 | `raw_path` | `root/kind/platform/key.json.gz` |
| CT-11 | Claves hostiles: vacía, `..`, `/`, `\`, espacio, `LA1_1\n` | `ValueError` (exige `fullmatch`) |
| CT-12 | `version` distinta de 1; `fetched_at` sin zona horaria | `ValidationError` |
| CT-13 | Gzip truncado, basura, archivo vacío | excepción documentada en el contrato (hallazgo A-03) |
| CT-14 | `Patch`: 16.9 < 16.10; texto mal formado | orden numérico; `ValueError` |

### Cliente (hechos)

| ID | Caso | Esperado |
|---|---|---|
| CT-15 | `RiotPayload` de cada método entra en el sobre y valida con su modelo | cadena completa de arriba |
| CT-16 | Errores 4xx, 5xx, timeout: mensaje **y traceback completo** | sin PUUID, nombre, URL ni key (A-01) |
| CT-17 | LAN y LAS en match-v5 | consumen el mismo cupo de `americas` |

### Crawler y limpieza (hechos)

| ID | Caso | Esperado |
|---|---|---|
| CT-18 | Raíz que usa el productor y la que usa el consumidor | la misma (A-05) |
| CT-19 | `.tmp`, `quarantine/`, partida sin timeline | `srl_data` no usa ninguno |
| CT-20 | Carpeta, prefijo del ID, `platform` del sobre y `platformId` | coherentes (A-06) |
| CT-21 | Cortar el crawler a mitad de una escritura y reanudar | solo se repite el documento cortado |
| CT-22 | Mismo jugador en SOLO y FLEX; entrada de league mala | `scanned_until` y tier por cola (A-02); las demás entradas sirven |
| CT-23 | `verify_raw` con duplicado, incompleta, ilegible y cuarentena | los cuenta, y `build_clean` coincide |

### Fronteras (hecho)

- CT-24: análisis de imports (`ast`) de todos los paquetes contra las flechas del ADR 0002 §1 y
  `docs/architecture.md`. Un paquete nuevo sin regla hace fallar el test.

Los identificadores `A-nn` son los hallazgos del informe W1-05.

## E2E (W3-07)

`uv run python tests/e2e/run.py` (Docker, pnpm y un navegador de Playwright). Genera 2400
partidas sintéticas, levanta un proyecto de compose propio (`srl-qa-e2e`) y lo borra al acabar.

| Paso | Comprueba |
|---|---|
| Cargador | carga con `SRL_API_ENV=local`; en producción rechaza lo sintético |
| `test_api_real.py` | la API sirve cada documento tal como se publicó; errores, caché y usuario de solo lectura. Sin límite de peticiones |
| `web.spec.ts` | todas las fichas, filtros, grupos, tablas y comparador muestran lo publicado; axe y móvil. Con el límite de producción |

`--data <carpeta>` reutiliza una publicación; `--keep` deja el stack levantado. En la suite
normal `test_api_real.py` se salta.

## Cobertura y CI

- CI repite `just check`: ruff, formato, mypy, pytest. Con Python 3.12 fijado.
- El job `python` levanta PostgreSQL 16 y define `SRL_TEST_DATABASE_URL`. En local, sin la variable,
  esos tests se saltan.
- Job `api-image`: construye la imagen de la API y espera su healthcheck.
- Job `e2e`: `tests/e2e/run.py`.
- Job `web`: `pnpm install --frozen-lockfile`, lint, typecheck, `test`, build y `test:e2e` con el
  Chromium de Playwright, en Node 24.
- Actions fijadas por SHA y `persist-credentials: false` en cada checkout.
- Meta: 80 % **por paquete**. Hoy `fail_under` es global: un paquete sin tests puede quedar oculto.
  Siguiente paso: un `coverage report --include=... --fail-under=80` por paquete en `ci.yml`.
- mypy no revisa los tests (`files` solo cubre `src`).
- Job `compose`: valida la configuración con los valores por defecto y con `infra/.env.example`.
  No construye imágenes ni levanta servicios (de eso se ocupa `api-image`). Siguiente paso posible: exigir puertos en `127.0.0.1`.
