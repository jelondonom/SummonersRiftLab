# infra — servicios locales (Windows)

Levanta Postgres 16, MLflow y la API con Docker. Todo escucha solo en `127.0.0.1`.

## Requisitos
1. **Docker Desktop** abierto (el daemon debe estar corriendo).
2. **uv** y **just**. Instalación (PowerShell):

```powershell
winget install --id Docker.DockerDesktop -e
winget install --id astral-sh.uv -e
winget install --id Casey.Just -e
```

Cierra y vuelve a abrir PowerShell para que reconozca `uv` y `just`.

## Uso (desde la raíz del repo)
```powershell
# Opcional: sin infra/.env se usan los valores de desarrollo. No sobrescribe uno que ya tengas.
if (-not (Test-Path infra/.env)) { Copy-Item infra/.env.example infra/.env }
just up                       # construye, levanta y espera a que estén healthy
just up postgres mlflow       # sin la API (para correrla con `just api`)
just ps                       # estado y salud
just logs                     # logs de todo; o: just logs mlflow
just down                     # detiene (conserva datos)
just reset                    # PELIGRO: detiene y BORRA los volúmenes (Postgres y MLflow)
```

## URLs locales
| Servicio | URL | Credenciales (solo desarrollo) |
|---|---|---|
| Postgres (escritor) | `postgresql://srl:srl@127.0.0.1:5433/srl` | `srl` / `srl` |
| Postgres (lector, API) | `postgresql://srl_api:srl_api@127.0.0.1:5433/srl` | `srl_api` / `srl_api` |
| MLflow | http://127.0.0.1:5000 | sin login |
| API | http://127.0.0.1:8000/health (docs en `/docs`) | sin login |

Los puertos y credenciales se cambian en `infra/.env` (`POSTGRES_*`, `DB_READER_*`, `MLFLOW_PORT`).
El compose no lee el `.env` de la raíz, que es el de la aplicación (ahí va la Riot API key).

Postgres usa el **5433** porque el 5432 suele estar ocupado por otra instalación u otro proyecto.
Si cambias el puerto o las credenciales, actualiza también `DATABASE_URL` en el `.env` de la raíz.

## API
El compose construye `infra/api/Dockerfile` (contexto: la raíz del repo) y la publica en `127.0.0.1:8000`.
Se configura en `infra/.env` (`API_PORT`, `SRL_API_*`).

Al hacer `just up`, en este orden:
1. `migrate` aplica las migraciones con el usuario escritor.
2. `db-roles` crea el usuario de solo lectura (`infra/postgres/reader.sql`).
3. La API arranca con ese usuario.

`/health` dice que la API vive. `/ready` da 503 hasta que se cargue una publicación de datos.
Si algo falla: `just logs migrate` o `just logs db-roles`.

El contenedor y `just api` usan el puerto 8000: no los corras a la vez.
El contenedor no recarga al editar código; para desarrollar la API usa `just api`.

## Problemas en Windows
- `os error 4551` (Control de aplicaciones bloquea un `.exe` del venv): usa `uv run python -m <herramienta>`.
  `just types` y `just api` ya lo hacen.

## Datos
- Volúmenes con nombre: `srl_pgdata` y `srl_mlflow_data` (MLflow guarda ahí sqlite y artefactos).
- Nada se escribe en el repo (`mlruns/` sigue ignorado).
- Estas credenciales son locales. Producción usa secretos del proveedor, nunca estos valores.
