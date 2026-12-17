FROM node:24-alpine AS deps
ENV IBM_TELEMETRY_DISABLED=true
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

# --- development: Vite dev server, source bind-mounted -------------------------
FROM deps AS dev
EXPOSE 5173
CMD ["node", "node_modules/vite/bin/vite.js", "--host", "0.0.0.0", "--port", "5173"]

# --- build the static site -------------------------------------------------------
FROM deps AS build
COPY . .
RUN npm test && npm run build

# --- production: Caddy serves the app and proxies the API -----------------------
FROM caddy:2-alpine AS prod
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD wget -qO /dev/null http://127.0.0.1/api/health || exit 1
