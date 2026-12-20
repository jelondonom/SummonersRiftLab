# Plan de la API

El contrato está en [ADR 0004](../../docs/adr/0004-contrato-api.md) y en
[`openapi.json`](openapi.json). Aquí van el estado y cómo operar la API.

## Estado

| Pieza | Estado | Tarea |
|---|---|---|
| Configuración, logs, cabeceras, CORS, `/health` | hecho | W3-02 |
| Tablas, migración inicial y `/ready` | hecho | W3-04a |
| `ApiError`, cargador, endpoints `/v1`, ETag, límite por IP, `openapi.json` | hecho | W3-04b |
| Medir p95 con un volumen realista | pendiente | cuando exista la publicación de `ml` (W3-05) |

## Configuración

| Variable | Quién la usa | Por defecto | Nota |
|---|---|---|---|
| `SRL_API_ENV` | API | `production` | `local` activa `/docs`, quita HSTS y permite `localhost:3000` |
| `SRL_API_CORS_ORIGINS` | API | vacío | Lista con comas. En producción, solo `https` |
| `SRL_API_ALLOWED_HOSTS` | API | `localhost,127.0.0.1` | Sin comodines. Incluir el host del healthcheck |
| `SRL_API_LOG_LEVEL` | API | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `SRL_API_RATE_LIMIT` | API | `120` | Peticiones por minuto e IP en `/v1`. `0` lo apaga |
| `DATABASE_URL` | API y migración | sin definir | En producción la API no arranca sin ella |
| `DATABASE_WRITER_URL` | cargador | sin definir | Usuario escritor |

Nada lee un `.env`: las variables vienen del entorno del proceso.
Las URL empiezan por `postgresql+psycopg://`.

## Operar (PowerShell)

Migrar, con `DATABASE_URL` de un usuario que puede crear tablas:

```powershell
uv run python -m srl_api.db.migrate
```

Cargar una publicación, con `DATABASE_WRITER_URL` definida:

```powershell
uv run python -m srl_api.loader data/published/patch_id=1624
```

Regenerar el contrato tras cambiar un endpoint o un modelo (un test falla si no coincide):

```powershell
uv run python -m srl_api.openapi
```

Despliegue: `uvicorn srl_api.main:app --no-server-header`.

## Cómo se comporta

- El cargador valida los cuatro archivos antes de tocar la base y reemplaza el parche en una
  transacción. Si algo falla, no cambia nada. El error dice archivo, línea y campo, sin valores.
- Cada petición lee de una foto fija de la base: el `ETag` y los datos son de la misma publicación.
- "Último parche" es el de número más alto. El ETag de `/v1/meta` sale de `loaded_at`: cambia
  con cada carga, también al volver a una publicación anterior.
- El cargador rechaza curvas y spikes de un segmento que la ficha no liste.
- Un `release_id` terminado en `-synthetic` solo se carga con `SRL_API_ENV=local`.
- Base caída o sin publicaciones: 503 `not_ready`.
- Los 404 de ruta y los 405 salen como `invalid_request`: el contrato no tiene código propio.
- El límite por IP vive en memoria: vale para una instancia. Detrás de un proxy hay que declarar
  `--forwarded-allow-ips`, o todos comparten la IP del proxy.
- La API abre las sesiones en solo lectura y corta las consultas a los 3 s. Un proxy en modo
  transacción (PgBouncer) puede rechazar esas opciones: revisarlo al elegir hosting.
- Cambiar un modelo de tabla exige una revisión nueva en `src/srl_api/db/migrations/versions/`.

## Tests de base de datos

Los que usan Postgres se **saltan** sin `SRL_TEST_DATABASE_URL`. Crean una base temporal y la
borran; no tocan las existentes. El usuario necesita permiso `CREATEDB`.
