from io import StringIO

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from pact_service.access.models import ApiKey

pytestmark = pytest.mark.django_db

STEP = {"pipeline": "loans", "step": "score", "context": {}}


def test_requests_without_a_key_are_rejected():
    client = APIClient()
    assert client.post("/v1/gate", STEP, format="json").status_code == 401
    assert client.get("/v1/decisions").status_code == 401


def test_health_endpoints_stay_open():
    assert APIClient().get("/healthz").status_code == 200


@pytest.mark.parametrize(
    "header", ["Bearer nope", "Token pact_abc_def", "Bearer pact_deadbeef_wrong", "Bearer a b"]
)
def test_bad_keys_are_rejected(header):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=header)
    assert client.get("/v1/decisions").status_code == 401


def test_scopes_limit_what_a_key_can_do(api_client):
    pipeline = api_client("gate", "watch")
    auditor = api_client("read")
    assert pipeline.get("/v1/decisions").status_code == 403
    assert auditor.post("/v1/gate", STEP, format="json").status_code == 403
    assert pipeline.post("/v1/gate", STEP, format="json").status_code == 200
    assert auditor.get("/v1/decisions/verify").status_code == 200


def test_only_a_hash_of_the_key_is_stored():
    key, raw_key = ApiKey.issue("ci", ["read"])
    assert raw_key.startswith(f"pact_{key.prefix}_")
    assert raw_key not in (key.key_hash, key.prefix)
    assert key.matches(raw_key) and not key.matches(raw_key + "x")


def test_unknown_scopes_are_refused():
    with pytest.raises(ValueError):
        ApiKey.issue("bad", ["superuser"])


def test_issue_and_revoke_commands():
    out = StringIO()
    call_command(
        "pact_create_api_key", "loan-pipeline", "--scope", "gate", stdout=out, stderr=StringIO()
    )
    raw_key = out.getvalue().strip()
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw_key}")
    assert client.post("/v1/gate", STEP, format="json").status_code == 200

    call_command("pact_revoke_api_key", "loan-pipeline", stdout=StringIO())
    assert client.post("/v1/gate", STEP, format="json").status_code == 401
