# W3-08 — ZAP y Trivy sobre la pila del compose, y cierre de H-18 y H-21

Fecha: 2026-12-23. Revisado: `main` en `fed360b`.

**Veredicto: sin hallazgos críticos ni altos.** Uno medio (H-23, la web sin cabeceras de seguridad) y tres
bajos. Ninguno bloquea la ola. H-23 se arregla **antes del deploy**. H-18 y H-21 quedan cerrados.

## Cómo se hizo

- **Pila aislada.** Proyecto de compose `srl-security`, imágenes `srl-*:security` y puertos propios en
  `127.0.0.1` (Postgres 5477, MLflow 5077, API 8077, web 3077). No toca el proyecto `srl` del usuario ni el de qa.
  Se cargó una publicación **sintética** (`srl_ml.publish --sample 2400`): ningún dato real.
- **API en modo `local`** (con `/docs` y `/openapi.json`), y su cupo apagado mientras se escaneaba.
- **ZAP** en una red Docker **interna**, conectada solo a `web` y `api`. Se comprobó que no llega a internet, a
  ddragon ni al host: no escaneó nada ajeno al proyecto.
- **Trivy:** sufrió un compromiso de cadena de suministro en marzo de 2026 (GHSA-69fq-xp46-6x23; versiones 0.69.4
  a 0.69.6). Por eso:
  - se fijó una versión posterior por digest, y el digest coincide en Docker Hub y en GHCR;
  - las imágenes se exportaron a `.tar`, así que Trivy no recibió el socket de Docker ni el repo;
  - no se usa `trivy-action`.

| Herramienta | Imagen |
|---|---|
| ZAP 2.17.1 | `ghcr.io/zaproxy/zaproxy@sha256:d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c` |
| Trivy 0.77.0 | `aquasec/trivy@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36` |

Para repetirlo, con la pila levantada como `srl-security` (un override solo cambia las etiquetas a `:security`).
`$ZAP` y `$TRIVY` son las imágenes de la tabla:

```bash
docker network create --internal srl-security-zap
docker network connect --alias web srl-security-zap srl-security-web-1
docker network connect --alias api srl-security-zap srl-security-api-1
docker run --rm --network srl-security-zap -v "$PWD/zap:/zap/wrk" "$ZAP" zap-full-scan.py -t http://web:3000 -m 2 -j -I -J web.json -z "-config scanner.maxScanDurationInMins=12"
docker run --rm --network srl-security-zap -v "$PWD/zap:/zap/wrk" "$ZAP" zap-api-scan.py -t http://api:8000/openapi.json -f openapi -I -J api.json -z "-config scanner.maxScanDurationInMins=12"
docker save srl-api:security -o in/srl-api.tar
docker run --rm -v "$PWD/in:/in:ro" "$TRIVY" image --input /in/srl-api.tar
```

## Trivy

| Imagen | CRITICAL | HIGH | Con arreglo | Qué tiene arreglo |
|---|---|---|---|---|
| `srl-api` (python 3.12.16, Debian 12) | 2 | 87 | 5 medios, 1 bajo | `pip` 25.0.1 de la imagen base |
| `srl-web` (node 24.24.0, Debian 12) | 1 | 34 | **22 altos**, 6 medios | `npm` que trae la imagen base: `tar`, `glob`, `minimatch` |
| `srl-mlflow` (python 3.12.16, Debian 12) | 2 | 87 | 10 medios, 2 bajos | `pip` 25.0.1, en la base y en el venv |
| `postgres:16.16-alpine` | 1 | 32 | **todas** | `busybox` (r9 → r12) y `gosu` (compilado con Go 1.24.6) |

- **Lo que tiene arreglo no se usa en marcha.** `npm` y `pip` no se ejecutan: la web corre `node … next start`; la
  API, `uvicorn`, y MLflow, `mlflow server`. En Postgres, `gosu` solo actúa al arrancar, para dejar de ser root, y
  el fallo de `busybox` está en `wget`, que nadie ejecuta.
- **Los CRITICAL de Debian no tienen arreglo.** Son `zlib1g` CVE-2023-45853 (Debian no lo arreglará: afecta a
  minizip, que no se usa) y `libsqlite3-0` CVE-2025-7458 (hace falta que el atacante escriba el SQL). La API no
  usa SQLite. MLflow sí, pero solo con SQL propio y en local.
- **Configuración** (`trivy config infra/`): sin fallos en los Dockerfiles de la API y la web. MLflow no
  declara `HEALTHCHECK` (bajo: el compose define uno). Ningún secreto en las imágenes.
- **Bases de Debian 13 (trixie), escaneadas en remoto:** `python:3.12.16-slim-trixie` baja a 0 CRITICAL y
  53 HIGH (antes 2 y 87). `node:24.24.0-trixie-slim` quita el CRITICAL pero sube a **75 HIGH** (antes 34). A la
  web no le compensa.
- La compilación de `postgres:16.16-alpine` que se usa es la última publicada: el digest remoto es el local.

## ZAP

### Web: 4 avisos, todos de H-23
- Escaneo completo contra `http://web:3000`: araña normal, araña AJAX y escaneo activo. 76 URL y **110 reglas
  superadas**. Entre ellas: XSS reflejado, persistente y DOM, inyección SQL, de comandos y de plantillas,
  *path traversal*, CRLF y redirección externa.

| Regla de ZAP | Riesgo | Hallazgo |
|---|---|---|
| CSP no definida [10038] | Medio | H-23 |
| Sin cabecera contra marcos [10020] | Medio | H-23 |
| `X-Powered-By: Next.js` [10037] | Bajo | H-23 |
| Falta `X-Content-Type-Options` [10021] | Bajo | H-23 |

- Informativo [10031]: `parche` y `rol` vuelven en un atributo HTML. React los escapa y la regla activa de XSS
  reflejado no encontró nada.
- Ni la web ni la API dieron un solo error durante el escaneo.
- La web pide `versions.json` y `champion.json` a ddragon desde su servidor. Van con caché (`force-cache` y
  `revalidate`): el escaneo no las multiplica.

### API: sin avisos
- Escaneo activo con su OpenAPI: 12 URL importadas, 43 en total y **114 reglas superadas**, sin ningún aviso.
  Solo hubo informativos de 404 a rutas que no existen.
- Entre los dos escaneos, la API respondió unas 1 700 peticiones: 1 292 con 422 y **ninguna con 500**. Los únicos
  503 son de antes de cargar la publicación.
- **A mano:**

| Petición | Respuesta |
|---|---|
| `Origin` ajeno | 200, sin `Access-Control-Allow-Origin` |
| Preflight desde un origen ajeno | 400 |
| `Host` ajeno | 400 |
| `POST` | 405 |
| ID enorme | 422, que menciona el campo pero no el valor |

  Todas llevan CSP, `nosniff`, `X-Frame-Options` y `Referrer-Policy`.
- HSTS, y `/docs` y `/openapi.json` apagados en producción: ya lo cubren los tests de la API (`test_security.py`).

## Hallazgos nuevos

| ID | Severidad | Hallazgo | Dueño | Cuándo |
|---|---|---|---|---|
| H-22 | Baja | Un JSON muy anidado detiene el crawler en cada ejecución | ingestion | antes de las 20 000 partidas |
| H-23 | **Media** | La web no envía cabeceras de seguridad y anuncia `X-Powered-By: Next.js` | frontend | **antes del deploy** |
| H-24 | Baja | Las imágenes llevan gestores de paquetes que no usan, con vulnerabilidades conocidas | devops | antes del deploy |
| H-25 | Baja | `postgres:16.16-alpine` trae `busybox` y `gosu` con arreglos pendientes de publicar | devops | al publicarse la imagen nueva |

### H-22 — JSON muy anidado
- **Evidencia:** con una partida anidada 100 000 niveles, `crawl` termina con `RecursionError` en dos ejecuciones
  seguidas, y la partida sigue pendiente. Solo se descargaron 2 de las 5 partidas. Hay dos puntos:

  | Niveles | Qué pasa |
  |---|---|
  | 500 y 900 | La partida se omite bien (`UnwritableDocumentError`) |
  | 1 200 y 2 000 | `RecursionError` en `Storage.save` |
  | 3 000 o más | `RecursionError` en `response.json()` (`client.py:237`) |

  Los dos `except` solo capturan `ValueError`.
- **Impacto:** el mismo que H-21, por otra vía. Riot es una fuente de confianza y no se conoce ningún caso.
- **Arreglo:** capturar `RecursionError` junto a `ValueError`, en el cliente (respuesta ilegible) y en
  `Storage.save` (documento que no se puede guardar).

### H-23 — Web sin cabeceras de seguridad
- **Evidencia:** `next.config.ts` no define `headers()`. La portada responde sin CSP, sin `X-Content-Type-Options`,
  sin protección contra marcos y sin `Referrer-Policy`, y con `X-Powered-By: Next.js`. La API sí las tiene.
- **Impacto:** otra web puede enmarcar la nuestra (clickjacking). Un fallo futuro de XSS no tendría freno.
  Además, el navegador envía a ddragon el origen de la web con cada retrato (`Referer`). Hoy la web no tiene
  formularios con efectos ni contenido de usuarios. Es media porque la web será pública.
- **Arreglo:** la [CSP propuesta](#csp-propuesta), probada en el navegador.

### H-24 — Gestores de paquetes en las imágenes finales
- **Evidencia:** los 22 HIGH con arreglo de la web están en `/usr/local/lib/node_modules/npm`. El `pip` 25.0.1 de
  la API y de MLflow tiene 6 vulnerabilidades con arreglo.
- **Impacto:** no se ejecutan. Cada escaneo los marca y esconden lo que sí importa.
- **Arreglo:** en la etapa final, borrar `npm`, `npx` y `corepack` de la web y desinstalar `pip` de la API y de
  MLflow. Para la API y MLflow, pasar a `python:3.12.16-slim-trixie`. La web se queda en Debian 12.

### H-25 — `postgres:16.16-alpine`
- **Evidencia:** 1 CRITICAL y 32 HIGH, todos con arreglo, en `busybox` y en el binario `gosu`. Todavía no hay una
  compilación nueva de esa etiqueta.
- **Impacto:** bajo. Postgres solo se publica en `127.0.0.1`, `gosu` solo actúa al arrancar y nadie ejecuta `wget`.
- **Arreglo:** pasar a la compilación o la versión siguiente cuando salga, y volver a escanear antes del deploy.

## CSP propuesta

Para `apps/web/next.config.ts` (frontend). **Probada en el navegador**, con un proxy local que añadía estas
cabeceras a la web del compose:

| Página o acción | Resultado |
|---|---|
| Portada, detalle de campeón (4 gráficas), comparador con dos campeones (4 gráficas) y paso de una página a otra | Funcionan; ningún error de CSP en consola |
| Un retrato `<img>` de `ddragon.leagueoflegends.com` | Carga |
| Una imagen de otro dominio | Bloqueada, con el aviso de CSP |

Con datos sintéticos la web no enlaza retratos: sus `key` no existen en Data Dragon. Por eso el retrato se probó
insertando en la página un `<img>` de ddragon, como el que pinta `ChampionImage`.

```ts
const ddragon = new URL(process.env.SRL_DDRAGON_URL ?? "https://ddragon.leagueoflegends.com").origin;
const csp = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline'", // Next.js inyecta scripts en línea
  "style-src 'self' 'unsafe-inline'", // estilos en línea (Next/Image, Recharts)
  `img-src 'self' ${ddragon}`, // solo los retratos de Data Dragon
  "font-src 'self'",
  "connect-src 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const nextConfig: NextConfig = {
  // …lo que ya tiene (turbopack)
  poweredByHeader: false,
  async headers() {
    return [{
      source: "/:path*",
      headers: [
        { key: "Content-Security-Policy", value: csp },
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "Referrer-Policy", value: "no-referrer" },
        { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=(), usb=()" },
        { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
      ],
    }];
  },
};
```

- **`'unsafe-inline'` hace falta, comprobado:** sin él en `script-src`, el navegador bloquea los scripts en línea
  de Next.js. Sin él en `style-src`, bloquea los estilos en línea. En los dos casos las gráficas no se dibujan.
- **Mejora posterior:** un nonce por petición en `proxy.ts`, con `'strict-dynamic'`, quita `'unsafe-inline'` de
  `script-src`. Conviene si algún día la web muestra contenido de terceros.
- **`img-src` sale de `SRL_DDRAGON_URL`:** los tests apuntan esa variable a un servidor local. Next.js resuelve
  `headers()` en `next build`, así que el build de los tests también debe definirla.
- **En desarrollo** (`next dev`), Next.js necesita además `'unsafe-eval'`. Se añade solo en ese modo.
- **Al desplegar con HTTPS:** añadir `upgrade-insecure-requests` a la CSP y HSTS en el proxy TLS.
- **`no-referrer`:** ddragon no necesita saber desde qué web se pidió el retrato, y los retratos cargan igual.
- **Sin `Cross-Origin-Embedder-Policy`:** la web no lo necesita y podría bloquear los retratos.

## H-18 y H-21

Revisado el commit `a247c06`, con datos falsos y el CLI real, en dos ejecuciones seguidas.

| Caso | Resultado |
|---|---|
| Carácter suelto (`\ud800`) en un valor, en una clave y en un timeline | La partida se omite y no se vuelve a pedir; el resto se descarga |
| Página de league con un carácter suelto | Se salta y la división sigue (test del commit) |
| 20 documentos seguidos que no se pueden guardar | El crawler para, como debe |
| `platformId` con un nombre | `by_segment` usa la carpeta: el nombre no sale |
| Clave nueva con un nombre | Sale en `unmodeled_keys`, como estaba previsto: una persona lo lee antes de publicarlo (H-11) |
| Logs de todos los casos | Sin el nombre, la key ni los PUUID falsos |

**H-18 y H-21: resueltos.** La variante del JSON anidado queda abierta como H-22.

## Hallazgos anteriores
- **H-10** sigue abierto: las imágenes van por etiqueta. Los digests se fijan antes del deploy.

## Para el deploy (ola 4b)
- [ ] 🔴 H-23 arreglado: la CSP propuesta, o una más estricta.
- [ ] 🔴 Trivy sin CRITICAL ni HIGH **con arreglo** en las imágenes que se ejecutan (H-24, H-25).
- [ ] 🔴 ZAP contra la versión desplegada: HSTS, cookies (si las hay), `/docs` apagado y cupo de producción.
- [ ] Repetir con las mismas versiones por digest, o con otras más nuevas que no estén en un aviso.

## No cubierto
- **MLflow:** solo Trivy. Se publica en `127.0.0.1`, su API rechaza `Host` y `Origin` ajenos (403, comprobado) y no
  se despliega.
- **El escaneo autenticado:** no hay login.
- **Lighthouse y accesibilidad:** las mira frontend (`apps/web/LIGHTHOUSE.md`).
