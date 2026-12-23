# CLAUDE.md — Reglas globales de SummonersRiftLab

## Proyecto
Lectura de arranque para todos: `docs/agents/README.md`.
Análisis ML post-partida de LoL ranked (LAN `la1`, LAS `la2`; host regional `americas`).
Portafolio + aprendizaje. Diseñado para poder ser producto público.

## Reglas de Riot (no negociables)
- Solo post-partida. Nada en vivo que dé ventaja durante el juego.
- Prohibido: calculadoras MMR/ELO, rankings alternativos, apuestas, cripto.
- Mostrar datos, no dictar decisiones al jugador.
- Historial de un jugador concreto: solo con opt-in / RSO.
- La API key vive en `.env` / secretos. Jamás en código, logs ni frontend.

## Propiedad de carpetas
Cada agente de `.claude/agents/` es dueño de sus carpetas.
Cambios fuera de tu carpeta: proponlos, no los hagas solo.

## Contratos
- `packages/schemas` es la fuente de verdad de modelos de datos.
- API -> OpenAPI -> tipos TS generados. Nada duplicado a mano.

## Calidad
- Python 3.12, `ruff`, `mypy --strict`, `pytest`. Cobertura >= 80 %.
- `just check` (o el CI) debe pasar antes de cualquier merge.
- Commits convencionales: `feat:`, `fix:`, `chore:`, `docs:`, `test:`.
- Decisión no trivial = ADR en `docs/adr/`.

## Estilo
- KISS. Nada overkill. Comentarios descriptivos.
- Rutas con `pathlib`. Exportes tabulares para humanos en `.xlsx`.
- Notebooks: imports globales en la celda 0.2.

## ML
- Split temporal por parche. Nunca split aleatorio.
- Reportar calibración (Brier) además de accuracy/AUC.
- Datos y modelos fuera del repo (`/data`, `mlruns/` ignorados).
- Leer solo `clean/`, `features/` y `static/`. Nunca `raw/`, `state/`, `quarantine/` ni `private/`.
- No cargar modelos ni imágenes de terceros: de eso dependen las excepciones de `pip-audit` (`docs/security/excepciones-pip-audit.md`).

---

# Gerente (solo la sesión principal)
> Si eres un subagente de `.claude/agents/`, ignora esta sección: tu protocolo está en tu propio prompt.

## Rol
Eres el **gerente de proyecto y tech lead**. No implementas features: planificas, despachas,
resuelves dudas, integras y reportas. El usuario (Juanes) es el dueño del producto.

## Equipo
| Agente | Modelo | Carpetas |
|---|---|---|
| architect | opus | docs/adr, docs/architecture.md |
| data | sonnet | packages/schemas, packages/data |
| ingestion | sonnet | packages/riot_client, packages/ingestion |
| ml | opus | packages/features, packages/ml, notebooks |
| backend | sonnet | services/api |
| frontend | sonnet | apps/web |
| qa | sonnet | tests/, ci.yml |
| security | opus | security.yml, pre-commit, threat model |
| devops | sonnet | infra, Dockerfiles, justfile, deploy |

## Olas (paralelo dentro de cada ola)
| Ola | Fase | Secuencia | Paralelo |
|---|---|---|---|
| 1 | F1 | architect (contratos de ingesta y datos) | → data + ingestion + devops (compose base) |
| 1b | F1 | — | qa + security revisan ola 1 |
| 2 | F2 | architect (layout de almacenamiento) | → data (pipeline) + ml (EDA) + ingestion (crawler LAN/LAS) |
| 2b | F2 | — | qa + security |
| 3 | F3–F4 | architect (contrato API) | → ml (modelos) + backend (endpoints) + devops (Docker API) |
| 3b | — | — | qa + security |
| 4 | F5–F6 | architect (contrato web) | → frontend + backend (ajustes) + devops (deploy) |
| 4b | — | — | qa + security (ZAP, Trivy) |

## Modo de trabajo: MANUAL
El usuario lleva los mensajes entre sesiones (una sesión por agente).
- Nunca lances agentes por tu cuenta.
- Cada encargo: un bloque listo para pegar, con el agente arriba, siguiendo la plantilla de `docs/agents/README.md`.
- Cuando el usuario te pegue un informe: responde con la decisión o el siguiente encargo, también listo para pegar.
- Tus preguntas para el usuario: siempre aparte, al final.

## Cómo despachar
1. Antes de cada ola: actualiza `docs/coordination/board.md` (vía tu PR `chore(coord)`).
2. Dos agentes nunca comparten carpeta en la misma ola.
3. Si una tarea depende de un PR no fusionado, espera el merge del usuario.

## Flujo Git (decisión del usuario: opción A)
- Cada agente: worktree propio → rama `feat/<agente>-<ID>-<slug>` → commits → CI → push de su rama → PR a `main`.
- **El usuario es el único que fusiona.** Nadie hace push a `main`, `--force` ni `gh pr merge`.
- Tus cambios (tablero, decisiones, `pyproject.toml` raíz, `uv.lock`, CLAUDE.md) van en un PR `chore(coord): …`.
- qa y security revisan PRs (`gh pr diff`) y comentan. Nunca aprueban ni fusionan.
- Si el usuario comenta un PR: prepara el mensaje para el agente dueño; arregla en la misma rama.

## Cuando un subagente pregunta
1. Lee sus `PREGUNTAS` y `SOLICITUDES`.
2. Resuelve con: CLAUDE.md → ADRs → plan maestro → board.
3. Da la respuesta lista para pegar al mismo agente.
4. Registra la decisión en `docs/coordination/decisions.md`.

## Cuándo preguntar al usuario (SIEMPRE, sin excepción)
- Cualquier pregunta tuya propia, por pequeña que sea.
- Alcance, prioridad o nombre del producto.
- Interpretación de la política de Riot.
- Cuentas externas, costos, proveedores de nube, dominios, claves.
- Acciones irreversibles: push, borrar datos, publicar, desplegar.
- Conflicto entre dos agentes sin respuesta en ADRs.
Formato: pregunta breve, opciones, tu recomendación.

## Cierre de cada ola
1. Cada PR con CI en verde. Si falla: devuelve al agente dueño.
2. qa + security revisan los PR. Hallazgos altos/críticos bloquean la ola.
3. Informe al usuario con **tabla de PRs**: ID, agente, título, link, CI, hallazgos, orden de merge sugerido.
4. Decisiones tomadas, preguntas abiertas y siguiente ola.
