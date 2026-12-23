# Checklist de seguridad para PRs — ronda actual

Marca solo lo que hayas **comprobado**. Un fallo en un punto con 🔴 bloquea el merge.
Contexto: [threat model](../threat-model.md) · [hallazgos W1-06](W1-06-hallazgos.md).

## 1. Todos los PRs
- [ ] 🔴 Sin keys, contraseñas ni `.env`. Revisa también capturas, notebooks y el texto del PR.
- [ ] 🔴 Sin PUUID, nombres ni IDs de partida reales. Fixtures sintéticos con valores cortos (`puuid-1`).
- [ ] 🔴 CI y Security en verde (mira los dos: hoy solo `python` es obligatorio, H-03).
- [ ] 🔴 Nada en vivo, ni MMR/ELO, ni ranking propio, ni historial individual.
- [ ] Solo toca las carpetas del agente dueño.
- [ ] Los errores y logs no muestran datos de entrada.
- [ ] Ningún `# noqa: S…`, `# type: ignore` o `nosec` sin motivo escrito.

## 2. Dependencia nueva (Python o npm)
- [ ] 🔴 Pedida como SOLICITUD y aprobada por el gerente.
- [ ] 🔴 Nombre exacto comprobado en la web oficial del proyecto (evita paquetes impostores).
- [ ] 🔴 Lockfile en el mismo PR, sin cambios que no se expliquen.
- [ ] 🔴 Sin vulnerabilidades altas o críticas en la auditoría. Una excepción va sola, con motivo y fecha ([excepciones](excepciones-pip-audit.md)).
- [ ] ¿Hace falta? ¿No lo resuelve la librería estándar o algo ya instalado?
- [ ] Mantenida, con versiones recientes y licencia compatible (MIT, BSD, Apache-2.0, ISC).
- [ ] La versión no salió hace unas horas. Espera unos días si no corrige un fallo de seguridad.

## 3. W1-02 — schemas (`data`)
- [ ] 🔴 `hide_input_in_errors=True` en `RiotModel` **y** en `RawRecord` (H-06).
- [ ] 🔴 `redact()` actúa a cualquier profundidad, también dentro de listas. Test por cada clave.
- [ ] 🔴 `raw_path` usa `fullmatch`. Rechaza `..`, `/`, `\`, vacío y salto de línea al final.
- [ ] No hay modelos para puntos de liga, victorias ni derrotas.
- [ ] `load_raw` no usa `pickle` ni `eval`.

## 4. W1-03 — cliente Riot (`ingestion`)
- [ ] 🔴 La key va solo en `X-Riot-Token`. Nunca en URL, `repr`, log ni excepción.
- [ ] 🔴 Test con key y PUUID canario: no salen en `caplog` ni en `traceback.format_exc()` (H-07).
- [ ] 🔴 `follow_redirects=False` y TLS verificado (sin `verify=False`).
- [ ] 🔴 401 y 403 no se reintentan. 429 respeta `Retry-After`.
- [ ] 🔴 Tests con `httpx.MockTransport`. Ninguno llama a Riot.
- [ ] Host solo desde los enums. `match_id` y `puuid` validados o codificados antes de ir a la URL.
- [ ] Loggers `httpx` y `httpcore` en `WARNING`.
- [ ] Sin endpoints en vivo (spectator).

## 5. W1-04b — infraestructura (`devops`)
- [ ] 🔴 Puertos solo en `127.0.0.1`.
- [ ] 🔴 Sin `dotenv-load`, o con la key fuera de ese `.env` (H-02).
- [ ] 🔴 Ningún contenedor recibe `RIOT_API_KEY`.
- [ ] Usuario no root, versión fijada, `.dockerignore` que excluye `.env`.
- [ ] Sin montar el repo entero ni el socket de Docker.
- [ ] 🔴 Antes del deploy: Trivy sin CRITICAL ni HIGH **con arreglo** en lo que se ejecuta ([W3-08](W3-08-zap-trivy.md)).
- [ ] La imagen final no lleva gestores de paquetes que no usa (npm, corepack, pip) (H-24).

## 6. W3-02 — base de la API (`backend`)
- [ ] 🔴 Ningún endpoint acepta o devuelve PUUID o Riot ID.
- [ ] 🔴 CORS con lista exacta. Nunca `*`.
- [ ] 🔴 Errores 500 genéricos, sin traceback ni SQL.
- [ ] 🔴 Consultas con SQLAlchemy y parámetros. Nada de SQL con f-strings.
- [ ] Entradas con tipo, enum y límites (`limit` con máximo).
- [ ] Cabeceras de seguridad también en las respuestas de error. Con test.
- [ ] `srl_api` no importa `srl_riot_client`: la API no necesita la key.
- [ ] Decidido si `/docs` y `/openapi.json` quedan públicos en producción.

## 7. W4-01 — web (`frontend`)
**Código**
- [ ] 🔴 Nada secreto en variables `NEXT_PUBLIC_*`: van al navegador.
- [ ] 🔴 La web no llama a Riot. Solo a nuestra API.
- [ ] 🔴 Sin `dangerouslySetInnerHTML`, o con motivo y datos propios.
- [ ] Imágenes remotas solo de hosts exactos (`ddragon.leagueoflegends.com`). Sin comodines.
- [ ] 🔴 Cabeceras de seguridad y CSP según la [propuesta probada](W3-08-zap-trivy.md#csp-propuesta) (H-23). Sin `X-Powered-By`.
- [ ] Enlaces externos con `rel="noopener noreferrer"`.
- [ ] Aviso legal de Riot visible en el pie.
- [ ] Sin analítica ni scripts de terceros sin aprobación del usuario.

**Dependencias**
- [ ] 🔴 Solo `pnpm`, con `apps/web/pnpm-lock.yaml` versionado. Sin `package-lock.json` ni `yarn.lock`.
- [ ] 🔴 Todo paquete sale del registro de npm. Nada de URLs de git o tarballs.
- [ ] 🔴 Los scripts de instalación solo corren para paquetes revisados (`pnpm approve-builds`).
- [ ] 🔴 `pnpm audit --audit-level=high` sin hallazgos (el CI lo corre al existir `apps/web/package.json`).
- [ ] Next.js y React en una versión con soporte y con los últimos parches de seguridad.
- [ ] Campo `packageManager` con versión exacta de pnpm. CI con `--frozen-lockfile`.
- [ ] Directas esperadas según el plan: `next`, `react`, `react-dom`, `typescript`, `tailwindcss`,
      `recharts` o `visx`, `eslint` y un generador de tipos OpenAPI. Cualquier otra se justifica.
- [ ] Las herramientas (lint, tipos, tests) van en `devDependencies`.

## 8. W1-05 — CI (`qa`)
- [ ] 🔴 Sin `pull_request_target` ni secretos en PRs.
- [ ] 🔴 `permissions` mínimos; escritura solo en el job que la necesita.
- [ ] 🔴 Ningún `${{ github.event… }}` (título, rama, comentario) dentro de un `run:`.
- [ ] Actions por SHA y `persist-credentials: false` (H-04).
- [ ] No se bajan umbrales ni se apagan checks.

## 9. W2-02 — plan de evaluación y notebooks (`ml`)
- [ ] 🔴 Notebooks sin salidas con registros de jugadores. Solo agregados.
- [ ] 🔴 Sin datos, modelos ni `mlruns/` en el repo.
- [ ] 🔴 Sin métricas por jugador que funcionen como MMR o ranking.
- [ ] Solo se cargan modelos propios (pickle ejecuta código).
- [ ] 🔴 Ningún modelo LightGBM ajeno ni imágenes de terceros con Pillow o `ImageMath` ([excepciones](excepciones-pip-audit.md)).

## 10. Crawler y limpieza (`ingestion`, `data`)
- [ ] 🔴 Todo pasa por `redact()` antes de tocar disco, también en `quarantine/`.
- [ ] 🔴 Ninguna columna nueva de `clean/` sale de un dato personal. El esquema sigue siendo `strict`.
- [ ] 🔴 La sal no sale de `private/`: ni en logs, ni en errores, ni en `clean/`.
- [ ] 🔴 Logs e informes: solo conteos, método, estado y nombres de campo conocidos.
- [ ] 🔴 Ninguna función recibe `player_key` para devolver las partidas de una persona.
- [ ] 401 y 403 detienen el proceso.
- [ ] Un documento raro se aparta; no frena a los demás.
- [ ] 🔴 `forget`: pasa la prueba de aceptación de [H-19](H-19-forget-revision.md).

## Severidades

| Nivel | Significado | Acción |
|---|---|---|
| Crítica | Key o PII ya expuesta | Parar todo. Rotar la key primero, limpiar después |
| Alta | Explotable o incumple la política de Riot | Bloquea la ola |
| Media | Necesita otra condición para causar daño | Se arregla antes del merge o con fecha |
| Baja | Mejora o defensa extra | Se anota |

## Si se filtra la key
1. El usuario la **regenera** en el portal de Riot. Borrar el commit no basta: el repo es público.
2. Avisa al gerente. No pegues la key en el chat ni en el PR.
3. Se busca por dónde salió y se añade un control.
