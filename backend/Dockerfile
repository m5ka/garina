# Build context: the repository root (pyproject.toml and uv.lock live there).
#   docker build -f backend/Dockerfile --target prod .

FROM python:3.15-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /uvx /bin/
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH" \
    GARINA_DB_PATH=/data/db.sqlite3 \
    GARINA_CACHE_DIR=/data/cache \
    GARINA_SECRET_KEY_FILE=/data/secret_key \
    GARINA_STATIC_ROOT=/app/staticfiles
WORKDIR /app
RUN groupadd --gid 1000 garina \
 && useradd --uid 1000 --gid garina --home /app garina \
 && mkdir -p /data && chown garina:garina /data
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project

# --- development: code is bind-mounted, Django's autoreloading server ---------
FROM base AS dev
ENV GARINA_DEBUG=1
WORKDIR /app/backend
USER garina
EXPOSE 8000
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py refresh_inflections && python manage.py runserver 0.0.0.0:8000"]

# --- production: gunicorn ---------------------------------------------------------
FROM base AS prod
# owned by root: the server cannot change its own code
COPY backend/ /app/backend/
WORKDIR /app/backend
RUN GARINA_DEBUG=0 GARINA_SECRET_KEY=build-only python manage.py collectstatic --noinput \
 && chmod +x /app/backend/docker-entrypoint.sh
USER garina
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"
ENTRYPOINT ["/app/backend/docker-entrypoint.sh"]
# Threaded workers: a slow request ties up one thread, not a whole process. Workers are
# recycled now and then; the access log shows the client address Caddy passes on.
CMD ["gunicorn", "config.wsgi", "--bind", "0.0.0.0:8000", \
     "--workers", "3", "--worker-class", "gthread", "--threads", "8", \
     "--timeout", "30", "--graceful-timeout", "20", "--keep-alive", "5", \
     "--max-requests", "2000", "--max-requests-jitter", "200", "--no-control-socket", \
     "--access-logfile", "-", "--access-logformat", "%({x-real-ip}i)s %(t)s \"%(r)s\" %(s)s %(b)s %(L)ss", \
     "--forwarded-allow-ips", "*"]
