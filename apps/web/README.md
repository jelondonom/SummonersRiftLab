# apps/web

Frontend Next.js (App Router) + TypeScript estricto + Tailwind. Plan: [PLAN.md](PLAN.md).

Los datos salen de la API (`/v1`, [ADR 0004](../../docs/adr/0004-contrato-api.md)). El navegador no
la llama: lo hace el servidor de Next.

| Variable | Por defecto | Para qué |
|---|---|---|
| `SRL_API_URL` | `http://127.0.0.1:8000` | Dónde está la API. Solo servidor |
| `SRL_DDRAGON_URL` | `https://ddragon.leagueoflegends.com` | Retratos de campeón. Los tests la cambian |

El servidor de Next pide a Data Dragon `versions.json` y `champion.json`; el navegador carga los
retratos desde el mismo dominio. Si Data Dragon falla, las páginas salen sin imágenes. Los datos
sintéticos usan campeones inventados, así que no tienen retrato.

El parche se elige con `?parche=16.23`. Sin él se muestra el último publicado.
Resultados de rendimiento: [LIGHTHOUSE.md](LIGHTHOUSE.md).

Para verla con datos sintéticos, desde la raíz del repo:

```powershell
just up
uv run python -m srl_ml.publish <carpeta nueva> --sample 2400
$env:DATABASE_WRITER_URL = "postgresql+psycopg://srl:srl@127.0.0.1:5433/srl"
uv run python -m srl_api.loader <carpeta nueva>/published/patch_id=1624
# Opcional, para probar el selector de parche:
uv run python -m srl_ml.publish <carpeta nueva> --patch 16.23
uv run python -m srl_api.loader <carpeta nueva>/published/patch_id=1623
```

```bash
pnpm install
pnpm dev        # http://localhost:3000
pnpm lint
pnpm typecheck
pnpm build
pnpm test       # vitest + testing-library (jsdom)
pnpm test:e2e   # Playwright + axe sobre el build, con una API simulada
pnpm gen:api    # regenera src/lib/api/schema.d.ts desde services/api/openapi.json
```

Los e2e usan el **Edge instalado**, sin descargar navegadores. Otro: `PW_CHANNEL=chrome`.
En CI (`CI=true`) usan el Chromium de Playwright: `pnpm exec playwright install chromium`.

Reglas:
- Tipos de la API generados. No se escriben a mano (un test falla si se desfasan).
- Nunca usar la Riot API key en el frontend.
- Footer con aviso legal de Riot (texto del README raíz).
