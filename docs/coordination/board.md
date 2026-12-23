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
| W2-03, W3-03 | Limpieza, almacenamiento y modelos de la API | data |
| W2-05, I-01 | Crawler, Data Dragon, `verify_raw`, `revalidate` | ingestion |
| W3-04b | Cargador y endpoints `/v1` | backend |
| W3-05 | Publicación de resultados sintéticos | ml |
| W3-07a, b | Tests de contrato ingestion-data | qa |
| W4-03, W4-04 | Web conectada a la API, selector de parche y retratos | frontend |
| W3-06c | Cargador y web en el compose | devops |
| W1-01c | Diseño de `forget`, ETag y crudo en los ADR | architect |
| H-18, H-21, R-01 | Texto mal formado, informe de `verify` y league | ingestion |
| W3-04c | ETag de meta y controles del cargador | backend |
| W2-03b | Tests más rápidos y diccionario | data |

## En curso o siguiente (sin API key)

| ID | Tarea | Agente | Depende de | Estado |
|---|---|---|---|---|
| W3-07 | e2e contra la API real | qa | W4-04 | en revisión |
| W1-01d | Condiciones de `forget` y ajustes de los ADR 0002 y 0004 | architect | — | pendiente |
| H-19 | Orden `forget` y su test en data | ingestion, data | W1-01d | pendiente |
| W3-08 | ZAP y Trivy | security | — | pendiente |
| W4-05 | Web `standalone`, antes del deploy | frontend, devops | — | pendiente |

## Con API key (usuario)

| ID | Tarea | Quién | Depende de |
|---|---|---|---|
| K-01 | Clon aparte con su `.env` (key de desarrollo; personal antes de K-03) | usuario | — |
| K-02 | Piloto de 200 partidas | usuario | K-01 |
| K-03 | Descarga de 20 000 partidas | usuario | K-02 |
| W2-06 | Spike de stacks y modelos con datos reales | ml | K-03 (spike desde ~2 000) |
