"""Liveness and readiness probes.

``/healthz`` says the process is up. ``/readyz`` also checks the database and
cache, so an orchestrator only routes traffic once PACT can record decisions.
"""

import logging

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

import pact

logger = logging.getLogger(__name__)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def healthz(request: Request) -> Response:
    return Response(
        {"status": "ok", "version": pact.__version__, "code_commit": settings.PACT_CODE_COMMIT}
    )


def _check_database() -> bool:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            return cursor.fetchone() == (1,)
    except Exception:
        logger.exception("database readiness check failed")
        return False


def _check_cache() -> bool:
    try:
        cache.set("pact:readyz", "1", timeout=5)
        return cache.get("pact:readyz") == "1"
    except Exception:
        logger.exception("cache readiness check failed")
        return False


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def readyz(request: Request) -> Response:
    checks = {"database": _check_database(), "cache": _check_cache()}
    ready = all(checks.values())
    body = {"status": "ready" if ready else "unavailable", "checks": checks}
    return Response(body, status=200 if ready else 503)
