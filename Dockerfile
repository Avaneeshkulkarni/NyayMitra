# syntax=docker/dockerfile:1

FROM python:3.11-slim AS python-base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_SYSTEM_PYTHON=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    tesseract-ocr \
    tesseract-ocr-hin \
    tesseract-ocr-mar \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml ./
RUN uv pip install --no-cache -e ".[rag,llm]"

COPY config ./config
COPY db ./db
COPY ingestion ./ingestion
COPY rag ./rag
COPY mcp_server ./mcp_server
COPY api ./api
COPY eval ./eval
COPY data ./data
COPY sources.yaml ./

FROM python-base AS api
EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM python-base AS mcp-server
EXPOSE 8001
CMD ["python", "-m", "mcp_server.server"]
