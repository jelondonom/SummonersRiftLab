# Registro de decisiones del gerente

| Fecha | Agente | Pregunta | Decisión | Escalada al usuario |
|---|---|---|---|---|
| 2026-12-19 | todos | ¿Olas estrictas? | Adelantar en paralelo; meta: todo lo posible sin key | Sí (pedido del usuario) |
| 2026-12-19 | architect | ¿Cuándo se hace el crawler? | Ronda B, con HTTP simulado; piloto y descarga los lanza el usuario | No |
| 2026-12-19 | data, ingestion | Errores con PUUID o nombres | `raise ... from None`, `hide_input_in_errors=True` | No |
| 2026-12-19 | data, ingestion | Raíz de `raw_path` | `<data_dir>/raw` o `/quarantine`; `srl_data` recibe `data_dir` | No |
| 2026-12-19 | data | Redacción de nombres | Añadir `gameName` y `tagLine` a `REDACTED_KEYS` | No |
| 2026-12-19 | data | gzip corrupto | `load_raw` lanza `ValueError` | No |
| 2026-12-19 | ingestion | Clave de `player_scan` y paginación | (platform, queue, puuid); paginar IDs | No |
| 2026-12-19 | ingestion | League con una entrada inválida | Validar por entrada | No |
| 2026-12-19 | ml | ¿Runas en el modelo? | `perks` en `MatchParticipant` | No |
| 2026-12-19 | ml | Criterio 1 del spike con estadística ~0 | Solo frames con valor mínimo (50 en AP) | No |
| 2026-12-19 | ml | ¿Quién descarga Data Dragon? | `ingestion` (ADR 0003) | No |
| 2026-12-19 | backend | ¿Cómo llegan resultados a PostgreSQL? | Archivos y cargador (ADR 0004) | No |
| 2026-12-19 | backend | Entorno por defecto | `production`; `SRL_API_ENV=local` en `.env.example` | No |
| 2026-12-19 | frontend | Dependencias web | Aprobadas: recharts, openapi-typescript, vitest, testing-library, jsdom, playwright, axe | No |
| 2026-12-19 | architect, ml, data | Dependencias Python | Añadidas en `chore/coord-ronda-b` | No |
| 2026-12-19 | data, architect | ¿Guardar puntos de liga, victorias y derrotas? | No: se redactan antes de guardar | Sí: usuario eligió borrarlos |
| 2026-12-19 | architect | ¿Cuándo se borra el crudo? | Al cerrar el proyecto, al cambiar de titular de key o a petición | Sí: usuario |
| 2026-12-19 | data, ml | ¿Runas en `participants`? | Sí, columnas nuevas (ADR 0003) | No |
| 2026-12-19 | ingestion | Entrada inválida de league | Página completa en `raw/`; validar por entrada | No |
| 2026-12-19 | backend | ¿Arrancar sin `DATABASE_URL`? | Sí por ahora; exigirla cuando haya endpoints | No |
| 2026-12-19 | ml | Generador sintético propio | Se conserva para EDA y tests; `make_sample` con 3 parches | No |

## Pendiente del usuario
- Muestra mínima publicable (recomendado: 100 partidas y 30 jugadores, ya en ADR 0004).
- Protección de la key (H-01): clon aparte y regla `deny` sobre `.env`.
- Correo `noreply` en los commits.
- Parches a descargar (recomendado: tres consecutivos) y personal key.
- Antes de hacer público el producto: herramienta para borrar los datos de una persona.
