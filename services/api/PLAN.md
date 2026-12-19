# Plan de la API (W3-02)

Estado: **propuesta**. Los endpoints de datos esperan el ADR 0004 (contrato de API).
Lo único construido es la base: configuración, logs, errores, cabeceras, CORS y `/health`.

## 1. Principios
- Solo lectura (`GET`). La API sirve agregados ya calculados: no calcula ni llama a Riot.
- Solo post-partida y agregados por campeón, rol, tier y parche. Sin PUUID ni Riot ID.
- Datos y comparaciones, no órdenes. Sin MMR/ELO ni rankings de jugadores.
- `srl_api` importa `srl_schemas`; nunca `srl_ml` ni `srl_data`.

## 2. Endpoints propuestos

| Ruta | Parámetros | Devuelve |
|---|---|---|
| `GET /health` | — | Vida del proceso (**hecho**) |
| `GET /ready` | — | La base responde y hay una publicación activa |
| `GET /v1/meta` | — | Parches, roles, tiers, plataformas, fecha de los datos |
| `GET /v1/champions` | `patch`, `role`, `tier` | Campeones con datos y tamaño de muestra |
| `GET /v1/champions/{champion_id}` | `patch` | Resumen por rol y tier |
| `GET /v1/champions/{champion_id}/curves` | `patch`, `role`, `tier`, `metric` | Cuantiles por minuto |
| `GET /v1/champions/{champion_id}/spikes` | `patch`, `role`, `tier` | Cambio de win prob tras ítem o nivel, con intervalo |

- `metric`: `gold`, `cs`, `xp`, `damage`. El farm es `metric=cs`: no necesita ruta propia.
- `patch`: `^\d{1,2}\.\d{1,2}$`; si falta, el más reciente publicado.
- `role`: TOP, JUNGLE, MIDDLE, BOTTOM, UTILITY. `tier`: enum cerrado (Emerald+).
- `champion_id`: entero positivo acotado. Parámetros desconocidos: 422 (evita llenar la caché).
- Sin paginación: los campeones son menos de 200 y una curva tiene decenas de puntos.

Fuera de v1:
- **Stacks**: esperan el veredicto del spike (ADR 0002).
- **Comparar una partida concreta** contra la curva: es historial de un jugador, exige RSO (F7).

## 3. PostgreSQL

Quien escribe: ver la pregunta A1 de la sección 7. Propuesta de tablas:

| Tabla | Clave | Columnas |
|---|---|---|
| `publication` | `id` | `created_at`, `model_run_id`, `is_active` (solo una activa) |
| `champion` | `champion_id` | `key`, `name` |
| `champion_cell` | publicación, campeón, parche, plataforma, rol, tier | `n_games` |
| `curve_point` | celda, `metric`, `minute` | `p10`, `p25`, `p50`, `p75`, `p90`, `n_games` |
| `spike` | celda, `kind`, `ref_id` | `minute_median`, `delta_win_prob`, `ci_low`, `ci_high`, `n_games` |

- El parche se guarda como dos `smallint` (`major`, `minor`): 16.9 va antes que 16.10.
- Publicar = cargar una publicación nueva y activarla en **una transacción**. Volver atrás es
  reactivar la anterior.
- Se conservan las últimas N publicaciones; el resto se borra.
- Tamaño estimado (sin medir): del orden de cientos de miles de puntos por parche y plataforma.
  Importa si el hosting elegido tiene poco disco.
- Dos roles: migrador/cargador (escribe) y API (solo `SELECT`).
- SQLAlchemy 2 síncrono + Alembic en `services/api`. Sin caché externa (KISS).

## 4. Caché HTTP
- `ETag` = hash de (id de publicación, ruta, parámetros normalizados). Con `If-None-Match`
  se responde 304 sin consultar las tablas de datos.
- `Cache-Control`: `public, max-age=300` sin `patch`; `max-age=3600, stale-while-revalidate=86400`
  con `patch`. Nada `immutable`: un parche se puede volver a publicar.
- Todo lo demás (errores, `/health`, `/ready`) sale con `no-store` (**hecho**).

## 5. Seguridad

| Control | Estado |
|---|---|
| Errores con forma única, sin `detail`, sin eco de la entrada | hecho |
| Cabeceras: CSP, nosniff, DENY, Referrer-Policy, CORP, HSTS (producción) | hecho |
| CORS por lista exacta, solo `GET`, sin credenciales | hecho |
| Lista de hosts permitidos | hecho |
| Logs JSON con request id propio; sin IP, query, cabeceras ni mensajes de excepción | hecho |
| `/docs` y `/openapi.json` solo en local | hecho |
| Valores por defecto de producción; configuración inválida impide arrancar | hecho |
| Rate limiting | pendiente |
| Consultas solo con SQLAlchemy (parametrizadas), usuario de BD de solo lectura | pendiente |
| Mínimo de partidas por celda (lo fija el ADR 0004) | pendiente |

**Rate limiting** (antes de exponer la API): token bucket en memoria por IP, sin librerías
nuevas; 429 con `Retry-After`; la IP no se registra. Detrás de un proxy, la IP solo se toma de
cabeceras de proxies declarados (`--forwarded-allow-ips`). Vale para **una** instancia.

## 6. Configuración

| Variable | Por defecto | Nota |
|---|---|---|
| `SRL_API_ENV` | `production` | `local` activa `/docs`, quita HSTS y permite `localhost:3000` |
| `SRL_API_CORS_ORIGINS` | vacío | Lista con comas. En producción, solo `https` |
| `SRL_API_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Sin comodines. Incluir el host del healthcheck |
| `SRL_API_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |

Arranque en despliegue: `uvicorn srl_api.main:app --no-server-header`.

Tipos TS (ola 4): se generan desde `app.openapi()` sin levantar el servidor, así que no hace
falta publicar `/openapi.json` en producción.

## 7. Lo que necesito del ADR 0004

| # | Decisión | Propuesta |
|---|---|---|
| A1 | Cómo llegan los resultados de `ml` a PostgreSQL | `ml` escribe archivos; un cargador en `srl_api` los valida y publica |
| A2 | Dónde viven los modelos de respuesta y del archivo de publicación | `srl_schemas`; en `srl_api` solo error y salud |
| A3 | Forma exacta de curvas y spikes (métricas, cuantiles, minutos, unidades) | La de las secciones 2 y 3 |
| A4 | Mínimo de partidas por celda | `n_games >= 30`; debajo no se publica |
| A5 | Dimensiones: ¿plataforma separada o LAN+LAS juntas? ¿tier exacto o agrupado? | Juntas y por separado (`all`, `la1`, `la2`); tier exacto y `all` |
| A6 | Identidad de campeón, nombres e iconos | La API da `champion_id`, `key`, `name`; la web pide iconos a Data Dragon |
| A7 | ¿Se publica win rate, pick rate o ban rate? | No en v1: el producto es el escalado |
| A8 | Versionado | Prefijo `/v1` |

## 8. Orden de construcción tras el ADR
1. SQLAlchemy + Alembic + `/ready`.
2. Cargador de publicaciones.
3. `meta` y `champions`.
4. `curves`, luego `spikes`.
5. ETag, rate limiting, medición de p95.

Dependencias nuevas que habrá que pedir entonces: `sqlalchemy>=2`, `alembic`, `psycopg[binary]`.
