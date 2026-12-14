# One image for the API, the Celery worker and the one-shot migrate service.
# Targets: `runtime` (default services) and `dev` (adds test tooling and tests).

FROM ghcr.io/astral-sh/uv:0.13.6 AS uv

FROM python:3.11.14-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_NO_CACHE=1 \
    HF_HOME=/models/huggingface \
    SENTENCE_TRANSFORMERS_HOME=/models/sentence-transformers \
    MODEL_CACHE_DIR=/models

# libglib2.0-0 / libgomp1: runtime libs for opencv-python-headless and onnxruntime.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Non-root user. UID/GID are build args so the ./storage bind mount is writable on Linux
# hosts (set APP_UID/APP_GID to the host user's `id -u` / `id -g`).
ARG APP_UID=1000
ARG APP_GID=1000
RUN groupadd --gid "${APP_GID}" app \
    && useradd --uid "${APP_UID}" --gid "${APP_GID}" --no-create-home --shell /usr/sbin/nologin app \
    && mkdir -p /app/storage/uploads /models \
    && chown -R app:app /app /models

WORKDIR /app

COPY --from=uv /uv /usr/local/bin/uv
COPY requirements.txt ./
# --torch-backend cpu: torch comes only from the PyTorch CPU index (no CUDA wheels);
# every other package comes from PyPI.
RUN uv pip install --system --torch-backend cpu -r requirements.txt

COPY --chown=app:app alembic.ini ./
COPY --chown=app:app migrations ./migrations
COPY --chown=app:app app ./app

USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]

FROM runtime AS dev
USER root
COPY requirements-dev.txt ./
RUN uv pip install --system --torch-backend cpu -r requirements-dev.txt
COPY --chown=app:app pytest.ini ruff.toml ./
COPY --chown=app:app tests ./tests
USER app
CMD ["pytest", "-v"]
