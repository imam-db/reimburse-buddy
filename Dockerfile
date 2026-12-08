# syntax=docker/dockerfile:1.7
# Reimburse Buddy image for Cloudflare Containers (ADR 0014, docs/specs/deploy-cloudflare-containers.md).
# One image serves both the app and the demo; the Worker passes each instance its own environment.
# Build from the repo root:  docker build --platform linux/amd64 -t reimburse-buddy .

# ---- builder: Python environments and model downloads (only /app is kept) ----
FROM --platform=linux/amd64 python:3.11-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.8 /uv /usr/local/bin/uv

# Use the image's own Python for both virtualenvs, so the runtime stage (same base image) finds it at the same path.
ENV UV_PYTHON_PREFERENCE=only-system \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1

WORKDIR /app

# Dependencies first (cached while the lockfiles do not change). Same two environments as deploy/setup.sh:
# root `--no-dev --group web --group ocr --group rapidocr` (no test tools) and agent `--extra postgres`. No `--extra embed`: like the VPS, find_messages uses BM25
# only, so the app behaves the same as before the move (ADR 0014).
COPY pyproject.toml uv.lock README.md ./
COPY agent/pyproject.toml agent/uv.lock ./agent/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --no-dev --group web --group ocr --group rapidocr \
 && uv --directory agent sync --frozen --extra postgres

# Application code, then install the root project itself.
COPY src ./src
COPY web ./web
COPY data ./data
COPY agent ./agent
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --group web --group ocr --group rapidocr \
 && uv --directory agent sync --frozen --extra postgres

# RapidOCR models are downloaded once, here, so a cold start reads them from the image.
# RapidOCR 3.x keeps its det/cls/rec ONNX models inside its own package directory (/app/.venv/.../rapidocr/models)
#   and downloads them on the first RapidOCR() call, so calling it once here bakes them into /app/.venv.
RUN /app/.venv/bin/python -c "import numpy as np; from rapidocr import RapidOCR; RapidOCR()(np.full((64, 256, 3), 255, np.uint8)); print('rapidocr models ok')"

# ---- runtime ----
FROM --platform=linux/amd64 python:3.11-slim

# libgl1 and libglib2.0-0: OpenCV, which RapidOCR pulls in (same as deploy/setup.sh).
# poppler-utils: pdftotext, so PDF uploads with a text layer can be read (TesseractExtractor.extract tries it first).
# Tesseract itself stays out of the image, so scanned PDFs are still not readable.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 poppler-utils \
 && rm -rf /var/lib/apt/lists/*

# uv must be on PATH: web/reimburse_web/agent_bridge.py starts the agent as `uv --directory agent run ...`.
COPY --from=ghcr.io/astral-sh/uv:0.8 /uv /usr/local/bin/uv

RUN useradd --system --uid 10001 --home-dir /tmp/reimburse/home --no-create-home --shell /usr/sbin/nologin reimburse

# Code, virtualenvs and models stay root-owned and read-only for the service user.
COPY --from=builder /app /app

# The only writable place is /tmp/reimburse. The container disk is ephemeral: durable state lives in Neon.
RUN install -d -o reimburse -g reimburse -m 750 \
    /tmp/reimburse /tmp/reimburse/home /tmp/reimburse/home/.cache /tmp/reimburse/uv-cache \
    /tmp/reimburse/plans /tmp/reimburse/uploads /tmp/reimburse/agent-runs

ENV HOME=/tmp/reimburse/home \
    UV_CACHE_DIR=/tmp/reimburse/uv-cache \
    UV_NO_SYNC=1 \
    UV_PYTHON_PREFERENCE=only-system \
    UV_PYTHON_DOWNLOADS=never \
    REIMBURSE_PLAN_STORE=/tmp/reimburse/plans \
    REIMBURSE_WEB_UPLOADS=/tmp/reimburse/uploads \
    REIMBURSE_AGENT_LOG_DIR=/tmp/reimburse/agent-runs \
    PYTHONUNBUFFERED=1

WORKDIR /app
USER reimburse
EXPOSE 8080

# Exec form: uv replaces itself with uvicorn, which handles SIGTERM (graceful stop when the container sleeps).
CMD ["uv", "run", "--frozen", "--no-dev", "--group", "web", "--group", "ocr", "--group", "rapidocr", "uvicorn", "--app-dir", "web", "reimburse_web.app:app", "--host", "0.0.0.0", "--port", "8080"]
