# Tablero de coordinación

Lo mantiene el gerente. Los subagentes solo lo leen.

## Ola actual: 1 (F1 — Ingesta)

| ID | Tarea | Agente | Depende de | Estado | Criterio de hecho |
|---|---|---|---|---|---|
| W1-01 | Contratos de ingesta y datos (ADR 0002) | architect | — | pendiente | ADR aprobado, interfaces públicas definidas |
| W1-02 | Schemas Pydantic de match-v5 y timeline | data | W1-01 | pendiente | Modelos + tests + diccionario |
| W1-03 | Cliente async + rate limiter + reintentos | ingestion | W1-01 | pendiente | Tests 429/5xx/timeout, cobertura ≥ 80 % |
| W1-04 | docker-compose base (Postgres, MLflow) | devops | — | pendiente | `just up` funciona en Windows |
| W1-05 | Revisión de tests de la ola | qa | W1-02..04 | pendiente | CI verde |
| W1-06 | Revisión de seguridad de la ola | security | W1-02..04 | pendiente | Sin hallazgos altos |

Estados: pendiente · en curso · bloqueado · en revisión · hecho
