# apps/web

Frontend Next.js + TypeScript. Se crea en la fase F5:

```bash
pnpm create next-app@latest . --ts --tailwind --eslint --app --src-dir
```

Reglas:
- Tipos de la API generados desde OpenAPI. No se escriben a mano.
- Nunca usar la Riot API key en el frontend.
- Footer con aviso legal de Riot (ver README raíz).
