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
| 2026-12-20 | architect | ¿Poner al día LP y borrado del crudo en el ADR 0002? | Sí, junto con H-19 | No |
| 2026-12-20 | backend | ETag de `/v1/meta` | Usar `loaded_at` y enmendar el ADR 0004 | No |
| 2026-12-20 | backend | ¿Rechazar segmentos incoherentes al cargar? | Sí | No |
| 2026-12-20 | ml, backend | ¿Cómo se marcan los datos sintéticos? | Sufijo `-synthetic`; el cargador los rechaza en producción | No |
| 2026-12-20 | qa | Partida en cuarentena en `build_clean` (R-03) | Sigue como descartada; en el piloto mirar `quarantined_files` | No |
| 2026-12-22 | security | Alertas sin versión corregida (lightgbm, pillow) | Se ignoran una por una; revisar el 2027-01-22 | No |
| 2026-12-22 | architect, security | Diseño de `forget` | Aprobado con condiciones C1–C5 | No |
| 2026-12-22 | devops | Cupo de la API en producción | Se decide con el hosting, antes del deploy | Pendiente |
| 2026-12-22 | qa | Proyecto de compose | Uno por agente; `srl` es del usuario | No |

## Pendiente del usuario
- Clon aparte y piloto (K-01, K-02). Personal key antes de las 20 000 partidas.
- Parches a descargar (recomendado: tres consecutivos).
- Guardar cada petición de borrado fuera del repo y de la carpeta de datos (C3, por confirmar).
- Cupo de la API en producción (con el hosting).
- El 2027-01-22: revisar con security las excepciones de `pip-audit`.
- Correo `noreply` en los commits.
- Regla `deny` sobre `.env` en `.claude/settings.json`.
