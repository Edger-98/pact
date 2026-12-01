import io
import urllib.error
import urllib.parse
from email.message import Message
from pathlib import Path

import pytest

EXAMPLE_POLICY = (Path(__file__).parents[2] / "policies/examples/lending-baseline.yaml").read_text()


@pytest.fixture
def lending_source():
    return EXAMPLE_POLICY


@pytest.fixture
def api_client(db):
    """Return a factory: api_client("gate", "watch") gives a client with those scopes."""
    from rest_framework.test import APIClient

    from pact_service.access.models import ApiKey

    def make(*scopes):
        _, raw_key = ApiKey.issue(f"test-{'-'.join(scopes)}-{ApiKey.objects.count()}", list(scopes))
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw_key}")
        return client

    return make


class _Response(io.BytesIO):
    def __init__(self, response):
        super().__init__(response.content)
        self.status = response.status_code
        self.headers = Message()
        self.headers["Content-Type"] = response["Content-Type"]


@pytest.fixture
def pact_client(db, monkeypatch):
    """Return a factory for pact.client.PactClient whose HTTP goes through Django's test client."""
    from django.test import Client

    from pact import client as client_module
    from pact.client import PactClient
    from pact_service.access.models import ApiKey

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

    def make(*scopes):
        _, raw_key = ApiKey.issue(f"client-{ApiKey.objects.count()}", list(scopes))
        return PactClient("http://pact.test", raw_key)

    return make
