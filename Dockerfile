# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN groupadd --system pact && useradd --system --gid pact --home /app pact

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install ".[service]"

COPY manage.py ./

# CI passes the git commit being built. Every decision records it, so each
# Python check can be traced to its exact source. A build without it still
# runs; decisions then record "unknown" and evidence reports flag them.
ARG PACT_CODE_COMMIT=""
ENV PACT_CODE_COMMIT=${PACT_CODE_COMMIT}
LABEL org.opencontainers.image.revision=${PACT_CODE_COMMIT}

USER pact
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')"

CMD ["gunicorn", "pact_service.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--access-logfile", "-"]
