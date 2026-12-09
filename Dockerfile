# syntax=docker/dockerfile:1.7
#
# Three stages. The web stage builds the frontend into plain files once, on
# the build machine's own platform (no QEMU), since the output is the same
# for every architecture. The builder has uv and resolves the locked Python
# dependencies into /app/.venv. The runtime stage copies only that venv and
# the built frontend, runs as an unprivileged user, and carries no build
# tooling. Bump the digests deliberately (Dependabot proposes).

ARG NODE_IMAGE=node:26-slim@sha256:0266f6c9d930c7e62881a56f737231ea23fc02b0e96703da0784a09032f71389
ARG PYTHON_IMAGE=python:3.12-slim@sha256:78387bc3881b8273120a12ebe6c1ab22b018ccc2c9adf565ae1ac9b536e184ea
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.12.12@sha256:73d2665b478d8fa2de1cf105c6841f8e9cb6b09e568fc7700440c09f8fcd7ac4

FROM ${UV_IMAGE} AS uv

FROM --platform=$BUILDPLATFORM ${NODE_IMAGE} AS web
WORKDIR /web
# Dependencies first so the layer cache survives source changes.
COPY frontend/package.json frontend/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci
COPY frontend/ ./
RUN npm run build


FROM ${PYTHON_IMAGE} AS builder

COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0 \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app

# Dependencies first so the layer cache survives code changes.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

# Then the project itself, installed non-editable so the runtime stage
# needs only the venv. --reinstall-package rebuilds it every time: uv's cache
# keys a local project on pyproject.toml, so without it a rebuild after a code
# change can reinstall the old code from the cache mount.
COPY README.md ./
COPY inventory/ ./inventory/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable --reinstall-package inventory-system


FROM ${PYTHON_IMAGE}

# /data holds drawer.json, and the app's logs (and, later, backups). Mount
# the folder, never the single file: saving replaces the file by renaming a
# new one over it, which a single-file bind mount doesn't allow.
RUN groupadd --system --gid 1000 app \
 && useradd --system --uid 1000 --gid app --home-dir /app --no-create-home app \
 && mkdir -p /app /data \
 && chown app:app /data

COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --from=web /web/dist /app/static

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/data \
    DRAWER_FILE=/data/drawer.json \
    STATIC_DIR=/app/static \
    HOST=0.0.0.0 \
    PORT=8000

VOLUME ["/data"]
USER app
WORKDIR /app

# The web app and its API on one port. Publish it as you like
# (docker-compose.yml uses 8420).
EXPOSE 8000

# Healthy = the server answers /api/health. A missing or invalid drawer
# file is *not* unhealthy: the app stays up to say so.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["inventory", "--healthcheck"]

CMD ["inventory", "serve"]
