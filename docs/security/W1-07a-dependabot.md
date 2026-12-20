# W1-07a — Revisión de los PRs de Dependabot #16 a #20

Fecha: 2026-12-19 · Base: `main` en `7f054bd`. Los cinco tienen el CI en verde, los publica Dependabot
y no traen cambios ajenos a la dependencia y su lockfile. Ninguno corrige una vulnerabilidad: no hay urgencia.

| PR | Cambio | Decisión | Motivo |
|---|---|---|---|
| #16 | `setup-uv` 7.6.0 → 10.4.2 | **Fusionar** | El SHA es el del tag oficial. Mejora la seguridad de la caché |
| #17 | Tailwind 4.3.3 → 4.3.5 | **Fusionar** | Parche, publicado hace seis semanas |
| #18 | `uv` 0.13.17 → 0.14.0 en la imagen de la API | **Esperar al 2026-12-24** y fusionar | Salió hace dos días y trae cambios incompatibles |
| #19 | `@types/node` 24 → 26 | **Cerrar** | Usamos Node 24: los tipos deben coincidir |
| #20 | TypeScript 5.9 → 6.0 | **Cerrar por ahora** | `openapi-typescript` solo admite TypeScript 5 |

Orden: #16 y #17, en cualquier orden. No comparten archivos.

## Detalle

### #16 — fusionar
- `36300bab…` coincide con el tag `v10.4.2`, publicado el 2026-12-03. Desde la v8 los tags son inmutables.
- El CI del PR ya se ejecutó con esta versión. Solo usamos `python-version`, que sigue igual.
- Desde la v10 no usa la caché en eventos delicados, para evitar que la envenenen.
- A saber: ahora descarga `uv` de un espejo de Astral y deja GitHub como respaldo.

### #17 — fusionar
- Probado en local: lint, tipos, build y 11 tests en verde. `pnpm audit`: 0 vulnerabilidades.
- El lockfile baja `rolldown` de 1.5.1 a 1.5.0. Es una herramienta de los tests, no llega a la web, y
  1.5.0 no tiene vulnerabilidades conocidas. No bloquea.
- No se comparó el aspecto visual.

### #18 — esperar
- La imagen construye y `/health` responde 200 sin root. El CI **no** construye esta imagen: su verde
  no prueba este cambio.
- `uv` solo se usa al construir; no queda en la imagen final.
- Dependabot avisa de que no pudo aplicar su periodo de espera. Se aplica a mano: siete días.
- Si entretanto sale otra versión, Dependabot actualiza el PR y hay que repetir el build.

### #19 — cerrar
- El CI usa Node 24. Con tipos de Node 26, TypeScript aceptaría funciones que no existen al ejecutar.
- Se retoma al subir de versión de Node.

### #20 — cerrar por ahora
- Todo pasa hoy: lint, tipos, build y 11 tests. El problema viene en W4-03.
- `openapi-typescript` 7.13.0, ya aprobada, declara `typescript ^5.x`. Con TypeScript 6, npm rechaza la
  instalación. Forzándola generó bien un esquema mínimo, pero es una combinación sin soporte.
- Se retoma cuando `openapi-typescript` admita TypeScript 6.

## Hallazgos nuevos

**Estado (2026-12-20):** todos resueltos. Comprobado en la [revisión de W2-03 y W2-05](W2-03-W2-05-revision.md).

| ID | Severidad | Hallazgo | Dueño | Arreglo |
|---|---|---|---|---|
| H-13 | Baja | El CI no fija la versión de `uv`: `setup-uv` instala la última | gerente | `required-version` en `[tool.uv]` del `pyproject.toml` raíz |
| H-14 | Baja | El CI no construye la imagen de la API: un PR de Docker sale en verde sin probarse | qa | Job que ejecute `docker build -f infra/api/Dockerfile .` |
| H-15 | Baja | Dependabot volverá a proponer saltos mayores de `@types/node` y `typescript` | devops | `ignore` de `semver-major` para ambos en `dependabot.yml` |
