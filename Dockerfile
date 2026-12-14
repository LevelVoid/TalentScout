# Stage 1: Build Joveo-themed React frontend
FROM node:22-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm install
COPY frontend/ ./
RUN npm run build

# Stage 2: Python + uv runtime serving FastAPI + built frontend on Cloud Run
FROM python:3.12-slim AS runtime
WORKDIR /app

# Install uv binary from official distroless image
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    PORT=8080

COPY pyproject.toml uv.lock README.md ./
COPY src/ ./src/
RUN uv sync --frozen --no-dev

COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

EXPOSE 8080
CMD ["uv", "run", "--no-dev", "uvicorn", "talent_scout.api.app:app", "--host", "0.0.0.0", "--port", "8080"]
