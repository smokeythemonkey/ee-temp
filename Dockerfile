FROM ghcr.io/astral-sh/uv:python3.15-trixie-slim AS build
ENV UV_COMPILE_BYTECODE=1 \
  UV_LINK_MODE=copy

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
  uv sync --frozen --no-dev --compile-bytecode

FROM gcr.io/distroless/python3-debian13:nonroot

COPY --from=build /usr/local /usr/local
COPY --from=build /app /app

WORKDIR /app

ENV PATH="/app/.venv/bin:$PATH" \
  PYTHONUNBUFFERED=1 \
  PYTHONDONTWRITEBYTECODE=1

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD ["/usr/local/bin/python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8080/healthz', timeout=3)"]

USER nonroot:nonroot

ENTRYPOINT ["/app/.venv/bin/python", "-m", "uvicorn", "github_gists.main:app", "--host", "0.0.0.0", "--port", "8080"]

