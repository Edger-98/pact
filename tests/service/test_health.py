from unittest import mock

import pytest
from rest_framework.test import APIClient

import pact


@pytest.fixture
def client():
    return APIClient()


def test_healthz_reports_version_and_commit(client, settings):
    settings.PACT_CODE_COMMIT = "c" * 40
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "version": pact.__version__,
        "code_commit": "c" * 40,
    }


@pytest.mark.django_db
def test_readyz_when_dependencies_are_up(client):
    response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json()["checks"] == {"database": True, "cache": True}


@pytest.mark.django_db
def test_readyz_returns_503_when_database_is_down(client):
    with mock.patch("pact_service.health.views._check_database", return_value=False):
        response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json()["status"] == "unavailable"
