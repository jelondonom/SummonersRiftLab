# ADR 0001 — Monorepo con uv workspace

- Estado: aceptado
- Fecha: 2026-12-18

## Contexto
Varios paquetes Python (ingesta, datos, features, ML, API) y un frontend.
Varios agentes trabajan en paralelo y necesitan contratos compartidos.

## Decisión
Monorepo único. Python con `uv` workspace (un `uv.lock`). Frontend con `pnpm` en `apps/web`.
Prefijo `srl_` en módulos para evitar choques de nombres (`data`, `schemas`).

## Consecuencias
- Un solo lock: versiones coherentes entre paquetes.
- CI único y simple.
- Paquetes acoplados por diseño; separar exigiría extraerlos.
