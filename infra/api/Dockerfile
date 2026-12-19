# API FastAPI (srl-api). Multi-stage, usuario no root.
# Contexto de build: la RAÍZ del repo (es un workspace de uv con un solo uv.lock).
#   docker build -f infra/api/Dockerfile -t srl-api .

# ---- Etapa 1: venv solo con srl-api y sus dependencias, según uv.lock ----
FROM ghcr.io/astral-sh/uv:0.13.17 AS uv

FROM python:3.12.16-slim-bookworm AS builder
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy
WORKDIR /src
COPY pyproject.toml uv.lock ./
COPY packages ./packages
COPY services ./services
# --no-editable: el código queda instalado en el venv y la etapa final no necesita /src.
# --frozen: usa uv.lock tal cual.
RUN uv sync --frozen --no-dev --no-editable --package srl-api

# ---- Etapa 2: imagen final mínima (sin uv ni fuentes) ----
FROM python:3.12.16-slim-bookworm
ENV PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1
COPY --from=builder /opt/venv /opt/venv
RUN useradd --system --uid 10001 --no-create-home api
USER api
EXPOSE 8000
# La imagen slim no trae curl: se usa Python.
HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=5 \
    CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health', timeout=3)"]
# 0.0.0.0 es dentro del contenedor; al publicar el puerto usa 127.0.0.1:8000:8000.
CMD ["uvicorn", "srl_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
