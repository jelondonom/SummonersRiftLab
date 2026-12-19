# apps/web

Frontend Next.js (App Router) + TypeScript estricto + Tailwind. Plan: [PLAN.md](PLAN.md).

**Hoy muestra datos de ejemplo inventados.** No hay conexión con la API.

```bash
pnpm install
pnpm dev        # http://localhost:3000
pnpm lint
pnpm typecheck
pnpm build
```

Reglas:
- Tipos de la API generados desde OpenAPI. No se escriben a mano.
- Nunca usar la Riot API key en el frontend.
- Footer con aviso legal de Riot (texto del README raíz).
