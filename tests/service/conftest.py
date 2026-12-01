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
