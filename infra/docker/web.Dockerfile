# syntax=docker/dockerfile:1
# Imagem do frontend (Next.js, saída standalone). Contexto de build: frontend/.

ARG NODE_IMAGEM=node:24.24.0-trixie-slim

# --- Dependências: exatamente as do package-lock.json ---------------------------------
FROM ${NODE_IMAGEM} AS dependencias
WORKDIR /app
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm \
    npm ci --no-audit --no-fund

# --- Construção: next build com output "standalone" -----------------------------------
FROM ${NODE_IMAGEM} AS construcao
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY --from=dependencias /app/node_modules ./node_modules
COPY . .
# public/ é opcional no Next; a pasta vazia evita que o COPY da etapa final falhe.
RUN mkdir -p public && npm run build

# --- Execução: só o servidor standalone e os arquivos estáticos -----------------------
FROM ${NODE_IMAGEM} AS execucao
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000
COPY --from=construcao --chown=root:root /app/public ./public
COPY --from=construcao --chown=root:root /app/.next/standalone ./
COPY --from=construcao --chown=root:root /app/.next/static ./.next/static
# O Next grava cache de páginas e imagens em .next/cache durante a execução.
RUN mkdir -p .next/cache && chown node:node .next/cache

# Usuário "node" (uid e gid 1000), já presente na imagem oficial.
USER 1000:1000
EXPOSE 3000

HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=3 \
    CMD ["node", "-e", "fetch('http://127.0.0.1:3000/').then((r) => process.exit(r.ok ? 0 : 1)).catch(() => process.exit(1))"]

CMD ["node", "server.js"]
