# W1-06 — Hallazgos de la base

Fecha: 2026-12-19 · Revisado: `main` en `97b3ba5` (incluye el PR #3) y el ADR 0002 en `c5a450e`.

**Resumen:** 0 críticos, 1 alto, 7 medios, 4 bajos. Hoy no hay ninguna key expuesta: no existe `.env`
en el checkout principal ni en los worktrees. El alto bloquea **poner la key y lanzar el piloto**, no
los PRs de código.

| ID | Severidad | Hallazgo | Dueño | Estado |
|---|---|---|---|---|
| H-01 | **Alta** | Un `.env` en el repo lo pueden leer todas las sesiones de agentes | gerente + usuario | abierto |
| H-02 | Media | `set dotenv-load` entrega la key a todo lo que lanza `just` | devops | **resuelto** (PR #15) |
| H-03 | Media | Los checks de seguridad no son obligatorios para fusionar | usuario | abierto |
| H-04 | Media | Actions fijadas por tag, no por SHA | security / qa | **resuelto** (PR #6 y #13) |
| H-05 | Media | Los hooks de pre-commit no están instalados | usuario | **resuelto** |
| H-06 | Media | Los errores de Pydantic muestran el PUUID y los nombres | data + ingestion | **resuelto** (PR #28) |
| H-07 | Media | El traceback de httpx muestra la URL con el PUUID | ingestion | **resuelto** (PR #29) |
| H-08 | Media | Los agentes con acceso a `raw/` pueden volcar PUUID en su sesión | gerente | abierto |
| H-09 | Baja | gitleaks no detectaba la key en texto suelto; pip-audit omitía las dependencias de desarrollo | security | **resuelto** |
| H-10 | Baja | Imágenes por tag, MLflow sin hashes; Dependabot no cubre Docker ni npm | devops | Dependabot **resuelto** (PR #15); digests y hashes, antes del deploy |
| H-11 | Baja | `redact()` es una lista negra: un campo personal nuevo se guardaría | architect + ingestion | se cierra al revisar `unmodeled_keys` en el piloto |
| H-12 | Baja | Datos crudos fuera de `/data` no están ignorados; sin plazo de borrado | gerente + architect | **resuelto**; sigue en H-19 y H-20 ([revisión](W2-03-W2-05-revision.md)) |

## H-01 — Alta — `.env` legible por los agentes
- **Evidencia:** el `README.md` raíz pide copiar `.env.example` a `.env` en el repo y poner ahí la
  key. Los agentes corren en el mismo PC y con el mismo usuario. No hay reglas en `.claude/`.
- **Impacto:** la key entra en el contexto de una sesión y de ahí puede pasar a un log, un informe o
  un commit público. Riot la bloquearía.
- **Arreglo, por orden de importancia:**
  1. **La key nunca vive en el repo ni en los worktrees.** Solo en un clon aparte, p. ej.
     `C:\srl-runner` (ADR 0002 §9). Es la única barrera real.
  2. Corregir el README raíz para que lo diga.
  3. Como segunda capa, crear `.claude/settings.json` (lo hace el gerente; security no edita `.claude/`):

```json
{
  "permissions": {
    "deny": [
      "Read(//**/.env)",
      "Read(.env.*)",
      "Read(!.env.example)",
      "Read(//c/srl-runner/**)"
    ]
  }
}
```

| Regla | Qué bloquea |
|---|---|
| `Read(//**/.env)` | Cualquier `.env` del PC. `//` es ruta absoluta; cubre los worktrees, que están fuera del repo |
| `Read(.env.*)` + `Read(!.env.example)` | Variantes como `.env.local`, salvo el ejemplo. El orden importa: `!` va después |
| `Read(//c/srl-runner/**)` | El clon con la key **y** los datos crudos |

**Límites.** Según la documentación de Claude Code, `deny` cubre Read, Edit, Write, Grep, Glob y
comandos reconocidos como `cat`, en todos los modos. **No** cubre un script de Python o Node que abra
el archivo, ni `grep -r`. Para PowerShell no lo garantiza. El sandbox del sistema no existe en
Windows nativo. Por eso el punto 1 no es opcional.

**Cómo comprobarla** (no se ha probado: exige editar `.claude/`): con una carpeta de prueba y un `.env`
falso, pide a una sesión que lo lea. Debe fallar. `.env.example` debe seguir abriéndose.

## H-02 — Media — `set dotenv-load := true` (resuelto)
- **Resuelto** en el PR #15 (W1-04c), comprobado el 2026-12-19 en `7f054bd` con una key falsa: un proceso
  lanzado por `just` ya no ve `RIOT_API_KEY`, y el compose toma sus valores de `infra/.env`.
- **Evidencia:** prueba con una key falsa. Con la opción, un `python` lanzado por `just` ve
  `RIOT_API_KEY`. Sin ella, no. Además `just` busca el `.env` en las carpetas superiores.
- **Impacto:** `just test`, `just check` y `just api` dan la key a pytest, a sus plugins y a toda
  dependencia. Una maliciosa la roba leyendo una variable.
- **Arreglo:** quitar la línea del `justfile` y separar los archivos:
  - `infra/.env` (con su `infra/.env.example`): `POSTGRES_*` y `MLFLOW_PORT`. Docker Compose lo lee
    solo, sin opciones. **Comprobado.**
  - `.env`: `RIOT_API_KEY`. `RiotSettings` ya lo lee por su cuenta; no necesita `just`.

## H-03 — Media — Checks de seguridad no obligatorios
- **Evidencia:** la regla `proteger-main` solo exige el check `python`.
- **Impacto:** un PR con un secreto o un CVE puede fusionarse con Security en rojo.
- **Arreglo:** en GitHub → Settings → Rules → `proteger-main`, añadir `secrets`, `dependencies` y
  `codeql`. Activar también *Secret scanning* y *Push protection*.

## H-04 — Media — Actions por tag (resuelto)
- **Resuelto**, comprobado el 2026-12-19 en `79564f7`: las 13 referencias a actions usan SHA y los 6
  `checkout` llevan `persist-credentials: false`.
- **Evidencia:** `zizmor` marcó como altas las actions sin SHA. Un tag se puede mover a otro commit.
- **Impacto:** si comprometen una action, su código corre en nuestro CI. Los permisos son de solo
  lectura y no hay secretos propios, así que el daño hoy es limitado.
- **Arreglo:** `security.yml` ya usa SHA. En `ci.yml` (qa), aplicar los mismos SHA de `checkout` y
  `setup-uv`, y `persist-credentials: false`.

## H-05 — Media — Hooks sin instalar (resuelto)
- **Resuelto**, comprobado el 2026-12-19: el hook está instalado desde el checkout principal, sirve a
  todos los worktrees y se ejecutó en un commit real. Si alguien corre `just setup` en un worktree, el
  hook pasa a depender de esa carpeta: hay que reinstalarlo desde el principal.
- **Evidencia:** `.git/hooks` no tiene `pre-commit`. Los worktrees comparten esa carpeta.
- **Impacto:** el primer control corre **después** del push a un repo público. Ya es tarde.
- **Arreglo:** una sola vez, desde el checkout principal (no desde un worktree, que se borra):
  `uv sync --all-packages` y `uv run pre-commit install`.
- **Nota Windows:** la primera instalación de gitleaks compila con Go. El Control de aplicaciones la
  bloqueó una vez y al reintentar funcionó. Si pasa, reintenta. **No desactives esa protección.**

## H-06 — Media — Errores de Pydantic con datos personales
- **Evidencia:** por defecto `str(ValidationError)` incluye el valor recibido. Probado:

| Caso | ¿Muestra el valor? |
|---|---|
| `hide_input_in_errors=True` en el modelo que se valida | No |
| Opción en `RiotModel`, pero no en `RawRecord` | **Sí**: manda el modelo exterior |
| `TypeAdapter(list[LeagueEntry])`, aunque `LeagueEntry` tenga la opción | **Sí** |
| `error.errors()`, incluso con la opción | **Sí** |

- **Impacto:** cada documento en cuarentena puede dejar un PUUID en logs o en un PR público.
- **Arreglo:** `data` pone la opción en `RiotModel` **y** en `RawRecord`. `ingestion` valida siempre
  con `RawRecord[...]` y registra solo tipo, ruta del campo y conteo, nunca el error completo ni
  `errors()`. Un test con un valor canario lo comprueba.

## H-07 — Media — Traceback con la URL
- **Evidencia:** `RiotError` no lleva la URL, pero `raise RiotError(...) from exc` muestra también el
  error de httpx, que sí la lleva. Probado: con `from exc` sale el PUUID; con `from None`, no.
- **Arreglo:** usar `from None` en el cliente y un test que busque un PUUID y una key canario en
  `traceback.format_exc()` y en `caplog`.

## H-08 — Media — Datos crudos en sesiones de agentes
- **Evidencia:** ADR §9: los agentes reciben la ruta de `raw/`, que contiene PUUID.
- **Impacto:** lo que una sesión imprime sale del PC hacia el proveedor del modelo.
- **Arreglo:** regla para `data` y `ml`: leer con código y mostrar solo conteos, esquemas o agregados.
  La regla `Read(//c/srl-runner/**)` de H-01 evita abrirlos directamente. Cuando exista el Parquet sin
  PUUID, `ml` usa solo ese.

## H-09 — Baja — Cobertura de los escaneos (resuelto en este PR)
- gitleaks detectó 4 de 5 formas de filtrar una key; falló con la key suelta en una frase. El hook
  `riot-api-key` detecta las 5.
- pip-audit usaba `--no-dev` y una versión sin fijar. Ahora audita todo con la versión de `uv.lock`.
  Resultado: 70 paquetes, 0 vulnerabilidades conocidas.

## H-10 — Baja — Imágenes y Dependabot (parcial)
- **Resuelto** en el PR #15: Dependabot ya cubre Docker, el compose y npm, y ya abrió PRs de Docker y npm.
- **Queda abierto**, para antes del deploy: digests en las imágenes y hashes en las dependencias de MLflow.
- **Evidencia:** PR #3 fija tags, no digests. El `Dockerfile` fija `mlflow`, pero no sus 88
  dependencias. `dependabot.yml` solo cubre `uv` y `github-actions`.
- **Arreglo:** añadir `docker`, `docker-compose` y, con W4-01, `npm`. Digest y hashes: antes del deploy.
  `cap_drop` y `no-new-privileges` son opcionales en local.

## H-11 — Baja — Lista negra en `redact()`
- **Impacto:** si Riot añade un campo personal, se guarda (solo en local) hasta que alguien lo note.
- **Arreglo:** en el piloto de 200 partidas, listar las **claves** (no los valores) y revisar las que no
  estén en los modelos. Repetir al cambiar de parche.

## H-12 — Baja — Datos fuera de `/data` y sin plazo
- **Evidencia:** `.gitignore` cubre `/data/*`. Si `SRL_DATA_DIR` apunta a otra carpeta del repo,
  `*.json.gz` y `*.sqlite` no se ignoran. El hook `archivos-prohibidos` ya los frena.
- **Arreglo:** añadir ambos patrones a `.gitignore`. Definir en el ADR de la ola 2 cuándo se borra el
  crudo.

## PR #3 (compose base): apto
Ya está fusionado. Sin hallazgos altos. Comprobado:
- Puertos solo en `127.0.0.1`. MLflow corre sin root (uid 10001).
- MLflow responde 403 a un `Host` o un `Origin` ajenos, aunque escuche en `0.0.0.0` dentro del
  contenedor.
- MLflow 3.18.2 y sus dependencias: 0 vulnerabilidades conocidas. No se escanearon los paquetes del
  sistema de las imágenes: falta Trivy (ola 4).
- La clave `srl` por defecto es aceptable solo en local.
