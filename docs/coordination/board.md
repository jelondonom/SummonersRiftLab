# Tablero de coordinación

Lo mantiene el gerente. Los subagentes solo lo leen.

Meta actual: **todo lo posible sin Riot API key**, con datos sintéticos.

Estados: pendiente · en curso · bloqueado · en revisión · hecho

## Ronda A (ola 1 y adelantos)

| ID | Tarea | Agente | Estado |
|---|---|---|---|
| W1-01 | ADR 0002 contratos de ingesta y datos | architect | hecho |
| W1-01b | Enmienda del ADR 0002 (hallazgos de qa y security) | architect | en curso |
| W1-02 | Schemas match-v5, timeline, league, sobre crudo | data | en curso |
| W1-03 | Cliente async, rate limiter, reintentos | ingestion | en curso |
| W1-04 | docker-compose base | devops | hecho |
| W1-04b | Verificación de `just up` y Dockerfile de la API | devops | hecho |
| W1-05 | Plan de pruebas y CI | qa | hecho |
| W1-06 | Threat model y controles | security | hecho |
| W2-01 | ADR 0003 almacenamiento | architect | hecho |
| W2-02 | Plan ML y utilidades de evaluación | ml | hecho |
| W3-01 | ADR 0004 contrato de la API | architect | hecho |
| W3-02 | Plan y base de la API | backend | hecho |
| W4-01 | Plan y esqueleto web | frontend | hecho |

## Ronda B (sin API key)

| ID | Tarea | Agente | Depende de | Criterio de hecho |
|---|---|---|---|---|
| W1-04c | Quitar `dotenv-load`, Dependabot, variables de la API | devops | W1-04b | La key no llega a las recetas |
| W1-05b | Actions por SHA | qa | W1-05 | CI en verde |
| W1-07 | Revisar PRs de data e ingestion | qa + security | W1-02, W1-03 | Sin hallazgos altos |
| W2-03 | Layout, esquemas pandera, `make_sample`, `build_clean` | data | W1-02, W2-01 | Muestra sintética consultable |
| W2-04 | EDA y features sobre la muestra sintética | ml | W2-03 | Notebooks ejecutan |
| W2-05 | Crawler, Data Dragon y `verify_raw` con HTTP simulado | ingestion | W1-02, W1-03 | Corte y reanudación sin repetir |
| W3-03 | `srl_schemas/api.py` | data | W1-02, W3-01 | Modelos con tests |
| W3-04 | Base de datos, cargador, endpoints, `openapi.json` | backend | W3-03 | Integración con datos sintéticos |
| W4-02 | Gráficas, tests web y job de CI de la web | frontend + qa | W4-01 | Tests en verde |

## Ronda C (sin API key)

| ID | Tarea | Agente | Depende de |
|---|---|---|---|
| W3-05 | Publicación de resultados sintéticos | ml | W2-04, W3-03 |
| W4-03 | Tipos generados y web conectada a la API | frontend | W3-04 |
| W3-06 | Compose completo (API y web) | devops | W3-04, W4-03 |
| W3-07 | Tests de contrato y e2e | qa | W3-05, W4-03 |
| W3-08 | ZAP y Trivy | security | W3-06 |

## Con API key (usuario)

| ID | Tarea | Quién | Depende de |
|---|---|---|---|
| K-01 | Personal key y clon aparte con su `.env` | usuario | decisión H-01 |
| K-02 | Piloto de 200 partidas | usuario | W2-05, K-01 |
| K-03 | Descarga de 20 000 partidas | usuario | K-02 |
| W2-06 | Spike de stacks y modelos con datos reales | ml | K-03 (spike desde ~2 000) |
