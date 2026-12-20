# Tablero de coordinación

Lo mantiene el gerente. Los subagentes solo lo leen.

Meta actual: **todo lo posible sin Riot API key**, con datos sintéticos.

Estados: pendiente · en curso · bloqueado · en revisión · hecho

## Hecho

| ID | Tarea | Agente |
|---|---|---|
| W1-01, W1-01b | ADR 0002 y enmiendas | architect |
| W1-02 | Schemas y sobre crudo | data |
| W1-03 | Cliente async y rate limiter | ingestion |
| W1-04, b, c | Compose base, verificación y entorno | devops |
| W1-05, b, c, d | Plan de pruebas y CI | qa |
| W1-06, W1-07, W1-07a | Threat model y revisiones | security, qa |
| W2-01 | ADR 0003 almacenamiento | architect |
| W2-02, W2-04 | Plan ML, EDA y features sintéticos | ml |
| W3-01 | ADR 0004 contrato de la API | architect |
| W3-02, W3-04a | Base de la API y base de datos | backend |
| W3-06a, b | API en el compose, conectada a Postgres | devops |
| W4-01, W4-02 | Web, gráficas y tests | frontend |

## En curso o siguiente (sin API key)

| ID | Tarea | Agente | Depende de | Estado |
|---|---|---|---|---|
| W3-03 | `srl_schemas/api.py`, redacción de LP, H-16, D-01 | data | — | en curso |
| W2-03 | Layout, pandera, `make_sample`, `build_clean` | data | W3-03 | pendiente |
| W2-05 | Crawler, Data Dragon, `verify_raw`, `revalidate`, H-17, I-01, I-02 | ingestion | — | en curso |
| W3-04b | Cargador, endpoints `/v1`, `openapi.json` | backend | W3-03 | pendiente |
| W3-05 | Publicación de resultados sintéticos | ml | W2-03, W3-03 | pendiente |
| W4-03 | Tipos generados y web conectada a la API | frontend | W3-04b | pendiente |
| W3-06c | Web en el compose | devops | W4-03 | pendiente |
| W3-07 | Tests de contrato y e2e completo | qa | W3-05, W4-03 | pendiente |
| W3-08 | ZAP y Trivy | security | W3-06c | pendiente |

## Con API key (usuario)

| ID | Tarea | Quién | Depende de |
|---|---|---|---|
| K-01 | Personal key y clon aparte con su `.env` | usuario | — |
| K-02 | Piloto de 200 partidas | usuario | W2-05, K-01 |
| K-03 | Descarga de 20 000 partidas | usuario | K-02 |
| W2-06 | Spike de stacks y modelos con datos reales | ml | K-03 (spike desde ~2 000) |
