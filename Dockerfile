# syntax=docker/dockerfile:1.7
# Reimburse Buddy image for Cloudflare Containers (ADR 0014, docs/specs/deploy-cloudflare-containers.md).
# One image serves both the app and the demo; the Worker passes each instance its own environment.
# Build from the repo root:  docker build --platform linux/amd64 -t reimburse-buddy .

# ---- builder: Python environments and model downloads (only /app and /opt/models are kept) ----
FROM --platform=linux/amd64 python:3.11-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.8 /uv /usr/local/bin/uv

# Use the image's own Python for both virtualenvs, so the runtime stage (same base image) finds it at the same path.
ENV UV_PYTHON_PREFERENCE=only-system \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    FASTEMBED_CACHE_PATH=/opt/models/fastembed

WORKDIR /app

# Dependencies first (cached while the lockfiles do not change). Same two environments as deploy/setup.sh:
# root `--group rapidocr` (no dev group) and agent `--extra postgres`. The agent also gets `--extra embed`
# (fastembed), so the model baked in below is really used by find_messages (setup.sh leaves it out).
COPY pyproject.toml uv.lock README.md ./
COPY agent/pyproject.toml agent/uv.lock ./agent/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --group rapidocr \
 && uv --directory agent sync --frozen --extra postgres --extra embed

# Application code, then install the root project itself.
COPY src ./src
COPY web ./web
COPY data ./data
COPY agent ./agent
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --group rapidocr \
 && uv --directory agent sync --frozen --extra postgres --extra embed

# Models are downloaded once, here, into paths that stay in the image.
# - fastembed: the pinned ONNX repo used by agent/reimburse_agent/retrieval.py, into FASTEMBED_CACHE_PATH.
# - RapidOCR 3.x keeps its det/cls/rec ONNX models inside its own package directory (/app/.venv/.../rapidocr/models)
#   and downloads them on the first RapidOCR() call, so calling it once here bakes them into /app/.venv.
RUN mkdir -p /opt/models/fastembed \
 && cd /app/agent \
 && /app/agent/.venv/bin/python -c "from reimburse_agent.retrieval import embedder; m = embedder(); assert m is not None, 'fastembed model did not load'; print('fastembed ok', len(list(m.embed(['halo dunia']))[0]))" \
 && /app/.venv/bin/python -c "import numpy as np; from rapidocr import RapidOCR; RapidOCR()(np.full((64, 256, 3), 255, np.uint8)); print('rapidocr models ok')"

# ---- runtime ----
FROM --platform=linux/amd64 python:3.11-slim

# libgl1 and libglib2.0-0: OpenCV, which RapidOCR pulls in (same as deploy/setup.sh).
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

# uv must be on PATH: web/reimburse_web/agent_bridge.py starts the agent as `uv --directory agent run ...`.
COPY --from=ghcr.io/astral-sh/uv:0.8 /uv /usr/local/bin/uv

RUN useradd --system --uid 10001 --home-dir /tmp/reimburse/home --no-create-home --shell /usr/sbin/nologin reimburse

# Code, virtualenvs and models stay root-owned and read-only for the service user.
COPY --from=builder /app /app
COPY --from=builder /opt/models /opt/models

# The only writable place is /tmp/reimburse. The container disk is ephemeral: durable state lives in Neon.
RUN install -d -o reimburse -g reimburse -m 750 \
    /tmp/reimburse /tmp/reimburse/home /tmp/reimburse/home/.cache /tmp/reimburse/uv-cache \
    /tmp/reimburse/plans /tmp/reimburse/uploads /tmp/reimburse/agent-runs

ENV HOME=/tmp/reimburse/home \
    UV_CACHE_DIR=/tmp/reimburse/uv-cache \
    UV_NO_SYNC=1 \
    UV_PYTHON_PREFERENCE=only-system \
    UV_PYTHON_DOWNLOADS=never \
    FASTEMBED_CACHE_PATH=/opt/models/fastembed \
    REIMBURSE_PLAN_STORE=/tmp/reimburse/plans \
    REIMBURSE_WEB_UPLOADS=/tmp/reimburse/uploads \
    REIMBURSE_AGENT_LOG_DIR=/tmp/reimburse/agent-runs \
    PYTHONUNBUFFERED=1

WORKDIR /app
USER reimburse
EXPOSE 8080

# Exec form: uv replaces itself with uvicorn, which handles SIGTERM (graceful stop when the container sleeps).
CMD ["uv", "run", "--frozen", "--group", "rapidocr", "uvicorn", "--app-dir", "web", "reimburse_web.app:app", "--host", "0.0.0.0", "--port", "8080"]
