# Threat model (STRIDE) — v1

- Base: ADR 0002 (ingesta), 0003 (almacenamiento) y 0004 (API). Código comprobado en `fed360b`.
- Alcance: ingesta, y API y web en el compose local. El deploy se anota como pendiente.
- Hallazgos con severidad y dueño: [`W1-06`](security/W1-06-hallazgos.md) y
  [`W2-03 y W2-05`](security/W2-03-W2-05-revision.md) y [`W3-08`](security/W3-08-zap-trivy.md) (ZAP y Trivy).
- Se revisa al cerrar cada fase.

## Qué protegemos

| Activo | Dónde vive | Si falla |
|---|---|---|
| Riot API key | `.env` de quien ejecuta el crawler | Riot bloquea la key y el producto |
| PUUID y datos crudos de jugadores | `raw/`, `quarantine/`, `state/` (solo local) | Se exponen terceros que no dieron permiso |
| Integridad de los datos | `raw/` → Parquet → modelos | Resultados falsos |
| Cuota de Riot | Memoria del limitador | 429 y posible bloqueo |
| Repo y CI | GitHub, **público** | Lo que se sube se da por filtrado, aunque se borre |
| Web y API | Contenedores; en local, solo en `127.0.0.1` | Una web ajena se aprovecha de quien la visita, o la API deja de responder |

## Límites de confianza

```mermaid
flowchart LR
    RIOT["Riot API"] -->|"1. JSON externo"| CLIENT["srl_riot_client<br/>tiene la key"]
    CLIENT --> CRAWL["srl_ingestion<br/>redacta y valida"]
    CRAWL -->|"2. PUUID en disco"| RAW[("raw/ quarantine/ state/")]
    RAW -->|"3. aquí se corta el PUUID"| DATA["srl_data → Parquet"]
    DATA -.-> PUB["PostgreSQL → API → web<br/>solo agregados"]
    AGENTS["Sesiones de agentes<br/>mismo PC y mismo usuario"] -.->|"4. no deben llegar"| CLIENT
    AGENTS -.->|"4"| RAW
    AGENTS -->|"5. push"| GH["GitHub público + CI"]
    DEPS["PyPI, npm, Docker, Actions"] -->|"6. código de terceros"| GH
```

## Amenazas

Estado: **hecho** (existe y se comprobó) · **diseño** (lo exige el ADR, falta el código) ·
**pendiente** (sin resolver; ver hallazgo).

| # | STRIDE | Amenaza | Mitigación | Estado |
|---|---|---|---|---|
| T1 | Información | Un agente lee la key del `.env` | Key solo en un clon aparte (ADR §9) + regla `deny` | pendiente: H-01 |
| T2 | Información | La key llega a procesos que no la necesitan | Sin `dotenv-load`; el compose usa `infra/.env` | hecho (H-02) |
| T3 | Información | La key llega al repo | `.gitignore`, gitleaks, hook `riot-api-key` en local y CI | hecho |
| T4 | Información | La key sale en logs, errores o URL | `SecretStr`, solo cabecera `X-Riot-Token`, sin redirecciones | hecho |
| T5 | Información | El PUUID o el nombre sale en un traceback | `hide_input_in_errors`, `raise … from None` | hecho (H-06, H-07); 20 casos de fallo con el crawler |
| T6 | Información | El PUUID sale de la carpeta cruda | `srl_data` escribe `player_key` (HMAC con sal local), nunca el PUUID | hecho; la sal fuera de `/data`: H-20 |
| T7 | Información | Riot añade un campo personal nuevo y se guarda | `redact()` + revisión de claves en el piloto | pendiente: H-11 |
| T8 | Información | Fixture o notebook con jugadores reales | Fixtures sintéticos, hook `puuid-real` | hecho (parcial: solo ve PUUID con su etiqueta) |
| T9 | Información | Un agente imprime registros de jugadores en su sesión | Leer con código, mostrar solo conteos | pendiente: H-08 |
| T10 | Información | Un agregado con pocas partidas delata a alguien | Mínimo de partidas en el ADR de la API | pendiente (ola 3) |
| T11 | Manipulación | JSON inesperado o corrupto de Riot | Validación Pydantic, cuarentena, parada tras 20 fallos | hecho; un texto mal formado frena el crawler: H-21 |
| T12 | Manipulación | Una clave externa escribe fuera de `raw/` | `raw_path` solo acepta `[A-Za-z0-9_-]+`, con `fullmatch` | hecho |
| T13 | Manipulación | Archivo a medias tras un corte | `.tmp` + `os.replace`; `_build.json` se escribe al final | hecho |
| T14 | Manipulación | Un PR con secretos o CVE llega a `main` | Checks de seguridad obligatorios | pendiente: H-03 |
| T15 | Suplantación | Host falso o redirección roba la key | HTTPS, hosts fijos por enum, sin redirecciones | hecho |
| T16 | Suplantación | Una web ajena llama a MLflow local | Puertos en `127.0.0.1`; MLflow rechaza `Host` y `Origin` ajenos | hecho |
| T17 | Repudio | No se sabe qué se descargó ni cuándo | `fetched_at` en cada archivo; `IngestReport` sin PII | hecho; leer el informe antes de pegarlo: H-18 |
| T18 | Servicio | Se agota la cuota o Riot bloquea la key | Limitador, `Retry-After`, un proceso por key, parada ante 401/403 | hecho |
| T19 | Servicio | El crudo llena el disco | Piloto de 200 partidas para medir | diseño |
| T20 | Privilegios | Dependencia o action maliciosa | Lockfile con hashes, pip-audit, actions por SHA, CodeQL | hecho; digests y hashes de imágenes antes del deploy: H-10. Dos alertas sin arreglo ignoradas hasta el 2027-01-22: [excepciones](security/excepciones-pip-audit.md) |
| T21 | Privilegios | Un artefacto de modelo ejecuta código al cargarse (pickle) | Cargar solo modelos propios | regla para la ola 3 |
| T22 | Información | Los datos de una persona vuelven tras borrarlos | Orden `forget`: filtra por contenido con una lista de HMAC (ADR 0003 §5) | diseño aprobado con condiciones; pendiente: [H-19](security/H-19-forget-revision.md) |
| T23 | Información | Se vuelve a identificar a alguien desde `clean/` (`match_id` es público) | `clean/` no se publica ni se comparte; `player_key` y `match_id` no llegan a la API | hecho en el esquema de la API; regla para lo demás |
| T24 | Manipulación | Una web ajena enmarca la nuestra (clickjacking) o un script inyectado se ejecuta | CSP, `frame-ancestors`, `nosniff` en la web | pendiente: H-23 ([propuesta probada](security/W3-08-zap-trivy.md#csp-propuesta)) |
| T25 | Privilegios | Una vulnerabilidad conocida en una imagen de contenedor | Trivy antes del deploy; imágenes sin herramientas que no se usan | escaneado; pendiente: H-24, H-25 |
| T26 | Servicio | Entradas raras o abuso tumban la API | Validación de entradas, 500 genérico, cupo por IP | hecho: ZAP activo sin ningún 500; cupo de producción pendiente |

## Fuera de alcance por ahora

| Tema | Cuándo |
|---|---|
| Cupo de la API en producción, HSTS en el proxy TLS, secretos del proveedor | Antes del deploy (ola 4) |
| ZAP y Trivy contra la versión desplegada | Ola 4b |
| RSO y opt-in | F7 |

## Riesgos aceptados

| Riesgo | Por qué |
|---|---|
| MLflow y Postgres locales sin login o con clave `srl` | Solo en `127.0.0.1` y sin datos de jugadores. **Nunca** valen fuera del PC |
| `Retry-After` sin tope | Obedecer a Riot protege la key. Si la espera es absurda, se corta a mano y se reanuda |
| El crudo no se cifra en disco | Es local. Se mitiga con el cifrado de disco de Windows, a criterio del usuario |
