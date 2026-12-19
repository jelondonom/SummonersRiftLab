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
Copy-Item .env.example .env   # opcional: sin .env se usan los valores por defecto de desarrollo
just up                       # construye, levanta y espera a que estén healthy
just ps                       # estado y salud
just logs                     # logs de todo; o: just logs mlflow
just down                     # detiene (conserva datos)
just reset                    # PELIGRO: detiene y BORRA los volúmenes (Postgres y MLflow)
```

## URLs locales
| Servicio | URL | Credenciales (solo desarrollo) |
|---|---|---|
| Postgres | `postgresql://srl:srl@127.0.0.1:5432/srl` | `srl` / `srl` |
| MLflow | http://127.0.0.1:5000 | sin login |

Los puertos y credenciales se cambian en `.env` (`POSTGRES_*`, `MLFLOW_PORT`).

## Datos
- Volúmenes con nombre: `srl_pgdata` y `srl_mlflow_data` (MLflow guarda ahí sqlite y artefactos).
- Nada se escribe en el repo (`mlruns/` sigue ignorado).
- Estas credenciales son locales. Producción usa secretos del proveedor, nunca estos valores.
