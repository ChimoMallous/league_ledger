# Matches .python-version. Render's native Python runtime does not offer 3.14,
# so the service ships as a container instead.
FROM python:3.14-slim

# uv ships as a static binary; copying it from the official image is the
# documented install. Pinned to match the uv_build range in pyproject.toml, so
# the image builds with the same toolchain as a local uv sync.
COPY --from=ghcr.io/astral-sh/uv:0.12.17 /uv /uvx /bin/

# UV_FROZEN makes the build fail rather than silently resolve new versions if
# uv.lock and pyproject.toml ever disagree.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_FROZEN=1

WORKDIR /app

# Dependencies in their own layer, so editing source does not reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --no-dev --no-install-project

COPY . .
RUN uv sync --no-dev

ENV PATH="/app/.venv/bin:$PATH"

# Render and Fly assign $PORT at runtime. Binding 0.0.0.0 is required to accept
# traffic from outside the container.
CMD ["sh", "-c", "fastapi run src/league_ledger/main.py --host 0.0.0.0 --port ${PORT:-8000}"]
