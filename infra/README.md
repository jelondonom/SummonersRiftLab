# infra — servicios locales (Windows)

Levanta Postgres 16 y MLflow con Docker. Todo escucha solo en `127.0.0.1`.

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
# Opcional: sin .env se usan los valores de desarrollo. No sobrescribe un .env que ya tengas.
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
just up                       # construye, levanta y espera a que estén healthy
just ps                       # estado y salud
just logs                     # logs de todo; o: just logs mlflow
just down                     # detiene (conserva datos)
just reset                    # PELIGRO: detiene y BORRA los volúmenes (Postgres y MLflow)
```

## URLs locales
| Servicio | URL | Credenciales (solo desarrollo) |
|---|---|---|
| Postgres | `postgresql://srl:srl@127.0.0.1:5433/srl` | `srl` / `srl` |
| MLflow | http://127.0.0.1:5000 | sin login |

Los puertos y credenciales se cambian en `.env` (`POSTGRES_*`, `MLFLOW_PORT`).

Postgres usa el **5433** porque el 5432 suele estar ocupado por otra instalación u otro proyecto.
Si tu `.env` es anterior a este cambio, pon `POSTGRES_PORT=5433` y el mismo puerto en `DATABASE_URL`.

## Imagen de la API
El contexto de build es la raíz del repo. Todavía no está en el compose.

```powershell
docker build -f infra/api/Dockerfile -t srl-api .
```

```powershell
docker run --rm -p 127.0.0.1:8000:8000 srl-api
```

Comprobar: http://127.0.0.1:8000/health

## Problemas en Windows
- `os error 4551` (Control de aplicaciones bloquea un `.exe` del venv): usa `uv run python -m <herramienta>`.
  `just types` ya lo hace con mypy.

## Datos
- Volúmenes con nombre: `srl_pgdata` y `srl_mlflow_data` (MLflow guarda ahí sqlite y artefactos).
- Nada se escribe en el repo (`mlruns/` sigue ignorado).
- Estas credenciales son locales. Producción usa secretos del proveedor, nunca estos valores.
