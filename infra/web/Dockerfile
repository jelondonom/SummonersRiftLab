# Web Next.js (apps/web). Multi-stage, usuario no root.
# Contexto de build: la raíz del repo.
#   docker build -f infra/web/Dockerfile -t srl-web .

# ---- Etapa 1: instalar y construir ----
FROM node:24.24.0-bookworm-slim AS builder
ENV CI=true NEXT_TELEMETRY_DISABLED=1 COREPACK_ENABLE_DOWNLOAD_PROMPT=0
# corepack toma la versión de pnpm de `packageManager` en package.json.
RUN corepack enable
WORKDIR /app
# Primero las dependencias: se reutilizan mientras no cambie el lockfile.
COPY apps/web/package.json apps/web/pnpm-lock.yaml apps/web/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY apps/web ./
# El build no necesita la API: las páginas se generan en cada petición.
# Al final se quitan las dependencias de desarrollo.
RUN pnpm build && pnpm prune --prod && rm -rf .next/cache

# ---- Etapa 2: imagen final (sin pnpm ni fuentes) ----
FROM node:24.24.0-bookworm-slim
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
WORKDIR /app
COPY --from=builder /app/package.json /app/next.config.ts ./
COPY --from=builder /app/node_modules ./node_modules
COPY --from=builder /app/.next ./.next
# La app es de root (solo lectura para `node`). Solo la caché de datos de Next es escribible.
RUN mkdir -p .next/cache && chown node:node .next/cache
USER node
EXPOSE 3000
# Se pide un archivo estático: no gasta peticiones del límite de la API.
HEALTHCHECK --interval=10s --timeout=5s --start-period=15s --retries=5 \
    CMD ["node", "-e", "fetch('http://127.0.0.1:3000/icon.svg').then(r=>process.exit(r.ok?0:1),()=>process.exit(1))"]
# 0.0.0.0 es dentro del contenedor; al publicar el puerto usa 127.0.0.1:3000:3000.
CMD ["node", "node_modules/next/dist/bin/next", "start", "-H", "0.0.0.0", "-p", "3000"]
