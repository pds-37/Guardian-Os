FROM node:24-alpine AS frontend-builder
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run typecheck && npm run build

FROM python:3.14-slim
WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:0.12.13 /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock README.md ./
COPY app/ ./app/
RUN uv sync --locked --no-dev --no-install-project
COPY alembic.ini ./
COPY alembic/ ./alembic/
COPY evaluation/ ./evaluation/
COPY --from=frontend-builder /src/frontend/dist ./frontend/dist
COPY --from=frontend-builder /src/frontend/demo-dist ./frontend/demo-dist
RUN useradd --create-home --uid 10001 guardian && mkdir /app/data && chown guardian:guardian /app/data
USER guardian
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
CMD ["sh", "-c", "python -m app.cli init-db && exec uvicorn app.main:app --no-proxy-headers --host 0.0.0.0 --port 8000"]
