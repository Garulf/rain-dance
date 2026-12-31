FROM node:24-bookworm-slim AS frontend
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY assets/icon.svg assets/
COPY web web
RUN npm run build

FROM python:3.13-slim-bookworm AS deps
COPY --from=ghcr.io/astral-sh/uv@sha256:af22a52f5eafef3d78e551599d405c02df61919d18028f0cea8eda93bc9986d0 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache

FROM python:3.13-slim-bookworm
WORKDIR /app
ENV PORT=8080 PYTHONDONTWRITEBYTECODE=1 PATH="/app/.venv/bin:$PATH"
COPY --from=deps /app/.venv .venv
COPY --from=frontend /app/dist dist
COPY raindance raindance
USER 65532:65532
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/api/health',timeout=3)"
CMD ["sh", "-c", "exec uvicorn raindance.server:app --host 0.0.0.0 --port \"$PORT\" --no-access-log"]
