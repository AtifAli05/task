FROM ghcr.io/astral-sh/uv:0.14.0 AS uv
FROM python:3.12-slim-bookworm AS base
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /srv
ENV UV_LINK_MODE=copy PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH=/srv/.venv/bin:$PATH
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 tesseract-ocr && rm -rf /var/lib/apt/lists/*
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY scripts/fetch_embedding.py /tmp/fetch_embedding.py
RUN python /tmp/fetch_embedding.py /models
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY backend/alembic.ini .
COPY knowledge_base /knowledge_base
USER 10001
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]

FROM base AS worker
USER root
COPY scripts/fetch_encoder.py /tmp/fetch_encoder.py
COPY evaluation ./evaluation
COPY frontend/lib/scenarios.json ./evaluation/scenarios.json
RUN python /tmp/fetch_encoder.py /models
RUN uv sync --frozen --no-dev --no-install-project --extra evaluation
USER 10001
CMD ["celery","-A","app.worker:celery","worker","--concurrency=2","--loglevel=WARNING"]
