# Comandos únicos del monorepo. Uso: just <comando>
set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]
# Carga .env (si existe) al entorno: el compose usa tus valores locales
set dotenv-load := true

# Instalar todo + hooks
setup:
    uv sync --all-packages
    uv run pre-commit install

lint:
    uv run ruff check .
    uv run ruff format --check .

fmt:
    uv run ruff check --fix .
    uv run ruff format .

# python -m: Control de aplicaciones de Windows puede bloquear mypy.exe
types:
    uv run python -m mypy

test:
    uv run pytest

# Todo lo que corre CI
check: lint types test

api:
    uv run uvicorn srl_api.main:app --reload

# ---------- Infraestructura local (Postgres + MLflow) ----------
compose := "docker compose -f infra/docker-compose.yml"

# Levanta Postgres y MLflow y espera a que estén healthy.
# --force-recreate: tras un choque de puerto, un reintento sin él arranca el contenedor sin publicarlo.
up:
    {{compose}} up -d --build --wait --force-recreate
    echo "Postgres: 127.0.0.1:{{env("POSTGRES_PORT", "5433")}} | MLflow: http://127.0.0.1:{{env("MLFLOW_PORT", "5000")}}"

# Detiene los servicios (conserva los datos)
down:
    {{compose}} down

# Estado y salud de los servicios
ps:
    {{compose}} ps

# Logs en vivo; opcional: just logs postgres | just logs mlflow
logs service="":
    {{compose}} logs -f --tail=100 {{service}}

# PELIGRO: borra los volúmenes (datos de Postgres y runs de MLflow). No se puede deshacer.
reset:
    echo "ATENCION: se borran los volumenes de Postgres y MLflow (pgdata, mlflow_data)."
    {{compose}} down -v
    echo "Reset completo. Usa 'just up' para empezar de cero."
