FROM node:24-alpine AS deps
WORKDIR /app
COPY package.json pnpm-lock.yaml ./
# corepack installs the pnpm version named in package.json
RUN corepack enable && pnpm install --frozen-lockfile

# --- development: Vite dev server, source bind-mounted -------------------------
FROM deps AS dev
EXPOSE 5173
CMD ["node", "node_modules/vite/bin/vite.js", "--host", "0.0.0.0", "--port", "5173"]

# --- build the static site -------------------------------------------------------
FROM deps AS build
COPY . .
RUN pnpm test && pnpm build

# --- production: Caddy serves the app and proxies the API -----------------------
FROM caddy:2-alpine AS prod
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
# not root (Caddy may still use port 80: see cap_add in docker-compose.yml)
USER 1000:1000
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD wget -qO /dev/null http://127.0.0.1/ || exit 1
