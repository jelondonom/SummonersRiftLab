# Comandos únicos del monorepo. Uso: just <comando>
set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]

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

types:
    uv run mypy

test:
    uv run pytest

# Todo lo que corre CI
check: lint types test

api:
    uv run uvicorn srl_api.main:app --reload

up:
    docker compose -f infra/docker-compose.yml up -d
