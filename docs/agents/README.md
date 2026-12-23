# Cómo trabajan los agentes en SummonersRiftLab

## Entorno
- Una sesión por agente. El usuario lleva los mensajes entre sesiones (modo manual).
- El gerente prepara cada encargo listo para pegar. Los agentes no hablan entre sí.
- El system prompt de cada agente está en `.claude/agents/<agente>.md` y en `docs/agents/PROMPTS.md`.
- Docker es uno solo para todas las sesiones. Usa tu propio proyecto (`-p srl-<agente>-<ID>`) y puertos, y apágalo al terminar. `srl` es el proyecto del usuario: no se toca. Nunca `down -v` sobre algo que no hayas creado.

## Lectura obligatoria al iniciar (en este orden)
1. `.claude/agents/<tu-agente>.md` — tu rol y protocolo.
2. `CLAUDE.md` — reglas globales.
3. `docs/plan-maestro.md` — visión, fases y modelos.
4. `docs/coordination/board.md` — tu tarea (ID) y criterio de hecho.
5. `docs/context/riot-policy.md` — límites legales del producto.
6. `docs/context/riot-api.md` y `docs/context/glossary-lol.md` — según tu tarea.
7. ADRs en `docs/adr/` relacionados con tu tarea.

## Plantilla de encargo (la usa el gerente)
```
Tarea: <ID> — <título>
Objetivo: <qué>
Archivos permitidos: <carpetas>
Contratos/ADR: <referencias>
Criterio de hecho: <de board.md>
Rama: feat/<agente>-<ID>-<slug>
Termina con el INFORME en el formato de tu prompt, incluido el link del PR.
```

## Entrega (obligatoria)
Al terminar o bloquearte, entrega siempre dos bloques `~~~~markdown` listos para copiar:
1. El INFORME completo.
2. Título y cuerpo del PR (`.github/pull_request_template.md`).

Si subiste una rama, añade una línea por PR:
`PR #<número> · <título> · <enlace> · CI: verde / rojo / corriendo`.
Sin `gh`, el enlace es `https://github.com/jelondonom/SummonersRiftLab/pull/new/<rama>`.

## Secretos
- La Riot API key **no** está en las sesiones de los agentes. Ningún agente la pide en el chat.
- Las pruebas usan fixtures grabadas y anonimizadas. Las llamadas reales irán por un canal
  aprobado por el usuario (a decidir en la ola 1).
