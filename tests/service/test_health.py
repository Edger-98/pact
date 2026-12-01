from unittest import mock

import pytest
from rest_framework.test import APIClient

import pact


@pytest.fixture
def client():
    return APIClient()


def test_healthz_reports_version(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": pact.__version__}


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
