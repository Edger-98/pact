"""The Python client against the real service, with HTTP routed through Django's test client."""

import io
import urllib.error
import urllib.parse
from email.message import Message

import pytest
from django.test import Client

from pact import client as client_module
from pact.client import PactClient, StepDenied
from pact_service.access.models import ApiKey
from pact_service.policies.services import save_policy

pytestmark = pytest.mark.django_db


class _Response(io.BytesIO):
    def __init__(self, response):
        super().__init__(response.content)
        self.status = response.status_code
        self.headers = Message()
        self.headers["Content-Type"] = response["Content-Type"]


@pytest.fixture
def pact(monkeypatch):
    django_client = Client()

    def urlopen(request, timeout=None):
        url = urllib.parse.urlsplit(request.full_url)
        path = url.path + (f"?{url.query}" if url.query else "")
        headers = {
            "HTTP_AUTHORIZATION": request.get_header("Authorization"),
            "HTTP_ACCEPT": request.get_header("Accept"),
        }
        if request.get_method() == "POST":
            response = django_client.post(
                path, request.data, content_type="application/json", **headers
            )
        else:
            response = django_client.get(path, **headers)
        wrapped = _Response(response)
        if response.status_code >= 400:
            raise urllib.error.HTTPError(
                request.full_url, response.status_code, "error", wrapped.headers, wrapped
            )
        return wrapped

    monkeypatch.setattr(client_module.urllib.request, "urlopen", urlopen)
    _, raw = ApiKey.issue("demo", ["gate", "watch", "read"])
    return PactClient("http://pact.test", raw)


def test_end_to_end(pact, lending_source):
    with pytest.raises(StepDenied, match="no active policy"):
        pact.require("loans", "score", {})
    save_policy(lending_source, activate=True)

    ok = pact.require(
        "loans",
        "score",
        {"step": {"kind": "inference"}, "model": {"id": "credit-risk-v7", "features": ["income"]}},
    )
    assert ok.allowed

    with pytest.raises(StepDenied) as info:
        pact.require(
            "loans",
            "send",
            {"data": {"note": "SSN 123-45-6789"}, "destination": {"zone": "partner"}},
        )
    assert info.value.decision.detected_classes == ["ssn"]

    assert pact.redact({"ssn": "123-45-6789"}) == ({"ssn": "[REDACTED:ssn]"}, ["ssn"])
    assert pact.watch("loans", "notify", {}).outcome == "allow"
    assert pact.verify_log()["ok"] is True
    assert pact.evidence_report()["summary"]["decisions"] == 4
    assert pact.evidence_report(markdown=True).startswith("# PACT evidence report")
