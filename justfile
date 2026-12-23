# Comandos únicos del monorepo. Uso: just <comando>
set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]
# Sin dotenv-load: la RIOT_API_KEY de .env no debe llegar a todo lo que lanza `just`.
# El compose lee solo infra/.env.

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

# python -m: Control de aplicaciones de Windows puede bloquear pytest.exe
test:
    uv run python -m pytest

# Todo lo que corre CI
check: lint types test

# python -m: Control de aplicaciones de Windows puede bloquear uvicorn.exe
# API local (activa /docs). Para otro modo: $env:SRL_API_ENV antes de `just api`.
api $SRL_API_ENV=env("SRL_API_ENV", "local") $DATABASE_URL=env("DATABASE_URL", "postgresql+psycopg://srl_api:srl_api@127.0.0.1:5433/srl"):
    uv run python -m uvicorn srl_api.main:app --reload

# ---------- Infraestructura local (Postgres + MLflow + API + web) ----------
compose := "docker compose -f infra/docker-compose.yml"

# --force-recreate: tras un choque de puerto, un reintento sin él arranca el contenedor sin publicarlo.

# Levanta todo y espera a que esté healthy. Sin API ni web (para desarrollar): just up postgres mlflow
up *services:
    {{compose}} up -d --build --wait --force-recreate {{services}}
    @{{compose}} ps

# Carga <SRL_DATA_DIR>/published/patch_id=<patch_id> en la base. Ej.: just load 1624
load patch_id:
    {{compose}} build api
    {{compose}} run --rm load /published/patch_id={{patch_id}}

# Detiene los servicios (conserva los datos)
down:
    {{compose}} down

# Estado y salud de los servicios
ps:
    {{compose}} ps

# Logs en vivo; opcional: just logs web | just logs api | just logs postgres | just logs mlflow
logs service="":
    {{compose}} logs -f --tail=100 {{service}}

# PELIGRO: borra los volúmenes (datos de Postgres y runs de MLflow). No se puede deshacer.
reset:
    echo "ATENCION: se borran los volumenes de Postgres y MLflow (pgdata, mlflow_data)."
    {{compose}} down -v
    echo "Reset completo. Usa 'just up' para empezar de cero."
