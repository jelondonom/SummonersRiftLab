# Plan de la API

El contrato está en [ADR 0004](../../docs/adr/0004-contrato-api.md). Aquí solo va el estado y
cómo operar la API.

## Estado

| Pieza | Estado | Tarea |
|---|---|---|
| Configuración, logs, errores, cabeceras, CORS, `/health` | hecho | W3-02 |
| Tablas, migración inicial y `/ready` | hecho | W3-04a |
| Cargador de publicaciones | pendiente | necesita `srl_schemas/api.py` (W3-03) |
| Errores con la forma `ApiError` del ADR 0004 | pendiente | necesita W3-03 |
| Endpoints `/v1`, ETag, `openapi.json` | pendiente | necesita W3-03 |
| `HEAD` en CORS y endpoints | pendiente | con los endpoints |
| Límite de 120 peticiones por minuto e IP | pendiente | antes de exponer la API |

Hoy los errores salen como `{"error": {code, message, request_id}}`. El ADR pide el objeto plano
`ApiError`: se cambia cuando exista el modelo, antes de publicar ningún endpoint.

## Configuración

| Variable | Por defecto | Nota |
|---|---|---|
| `SRL_API_ENV` | `production` | `local` activa `/docs`, quita HSTS y permite `localhost:3000` |
| `SRL_API_CORS_ORIGINS` | vacío | Lista con comas. En producción, solo `https` |
| `SRL_API_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Sin comodines. Incluir el host del healthcheck |
| `SRL_API_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `DATABASE_URL` | sin definir | `postgresql+psycopg://…`. Sin ella, `/ready` da 503 |

La API no lee ningún `.env`: las variables vienen del entorno del proceso.

## Base de datos

Con Postgres levantado (`just up`) y `DATABASE_URL` en la terminal (PowerShell):

```powershell
uv run python -m srl_api.db.migrate
```

- Migrar usa un usuario que puede crear tablas. La API arranca con uno de **solo lectura**.
- La API abre las sesiones en solo lectura y corta las consultas a los 3 s.
- Se envían como opciones de conexión. Un proxy en modo transacción (PgBouncer, algunos
  Postgres gestionados) puede rechazarlas: revisarlo al elegir hosting.
- Cambiar un modelo exige una revisión nueva en `src/srl_api/db/migrations/versions/`.

`/health` dice que el proceso vive. `/ready` dice que además la base responde y hay al menos una
publicación cargada.

## Tests de base de datos

Los de `tests/test_db_postgres.py` necesitan un Postgres real y se **saltan** sin
`SRL_TEST_DATABASE_URL`. Crean una base temporal y la borran; no tocan las existentes.
El usuario necesita permiso `CREATEDB`.

Despliegue: `uvicorn srl_api.main:app --no-server-header`.
