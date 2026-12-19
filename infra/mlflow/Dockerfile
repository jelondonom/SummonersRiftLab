# MLflow tracking server para desarrollo local. Multi-stage, usuario no root.
# Versión de Python y de MLflow fijadas: builds reproducibles.

# ---- Etapa 1: construir el venv con MLflow ----
FROM python:3.12.16-slim-bookworm AS builder
ARG MLFLOW_VERSION
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
RUN /opt/venv/bin/pip install "mlflow==${MLFLOW_VERSION}"

# ---- Etapa 2: imagen final mínima ----
FROM python:3.12.16-slim-bookworm
ENV PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1
COPY --from=builder /opt/venv /opt/venv
# Usuario no root. /mlflow se crea con su dueño para que el volumen nombrado lo herede.
RUN useradd --system --uid 10001 --no-create-home mlflow \
    && mkdir -p /mlflow/artifacts \
    && chown -R mlflow:mlflow /mlflow
USER mlflow
WORKDIR /mlflow
EXPOSE 5000
CMD ["mlflow", "server", "--host", "0.0.0.0", "--port", "5000"]
