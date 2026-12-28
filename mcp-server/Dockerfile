# Build context: this folder.
FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"
WORKDIR /app
RUN groupadd --gid 1000 garina && useradd --uid 1000 --gid garina --home /app garina
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project
COPY garina_mcp.py ./
USER garina
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"
# One process: the limit on requests to the backend is counted in it.
CMD ["uvicorn", "garina_mcp:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", \
     "--workers", "1", "--limit-concurrency", "100", "--no-server-header", "--no-access-log"]
