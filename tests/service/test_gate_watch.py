import pytest
from rest_framework.test import APIClient

from pact_service.ledger.models import DecisionRecord
from pact_service.ledger.services import verify_log
from pact_service.policies.services import save_policy

pytestmark = pytest.mark.django_db


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def active_lending(lending_source):
    return save_policy(lending_source, activate=True)


def scoring(model_id="credit-risk-v7", features=("income", "dti")):
    return {
        "pipeline": "consumer-loans",
        "step": "score_applicant",
        "run_id": "run-42",
        "context": {
            "step": {"kind": "inference"},
            "model": {"id": model_id, "features": list(features)},
        },
    }


def test_gate_allows_a_compliant_step_and_logs_it(client, active_lending):
    response = client.post("/v1/gate", scoring(), format="json")
    assert response.status_code == 200
    body = response.json()
    assert body["allowed"] is True
    assert body["outcome"] == "allow"
    assert body["policy_version"] == "lending-baseline@2026.12.1"

    record = DecisionRecord.objects.get(seq=body["decision_id"])
    assert record.mode == "gate"
    assert record.record_hash == body["record_hash"]
    assert record.context["model"]["id"] == "credit-risk-v7"
    sources = {e["rule"]: e["source"] for e in record.evaluations}
    assert sources["credit-model-in-register"] == "python"
    assert sources["no-ssn-outside-bank"] == "yaml"


def test_gate_denies_an_unapproved_model(client, active_lending):
    body = client.post("/v1/gate", scoring(model_id="challenger-v1"), format="json").json()
    assert body["allowed"] is False
    assert body["outcome"] == "deny"
    assert "not in the approved model register" in body["reasons"][0]


def test_gate_fails_closed_without_an_active_policy(client):
    body = client.post("/v1/gate", scoring(), format="json").json()
    assert body["allowed"] is False
    assert "fails closed" in body["reasons"][0]


def test_watch_records_a_violation_after_the_fact(client, active_lending):
    response = client.post("/v1/watch", scoring(features=["income", "age"]), format="json")
    assert response.status_code == 202
    body = response.json()
    assert body["violation"] is True
    assert body["outcome"] == "deny"
    assert DecisionRecord.objects.get(seq=body["decision_id"]).mode == "watch"


def test_watch_without_policy_is_recorded_not_denied(client):
    body = client.post("/v1/watch", scoring(), format="json").json()
    assert body["outcome"] == "recorded"
    assert body["violation"] is False


def test_every_call_extends_a_verifiable_chain(client, active_lending):
    for payload in (scoring(), scoring(model_id="x"), scoring(features=["race"])):
        client.post("/v1/gate", payload, format="json")
        client.post("/v1/watch", payload, format="json")
    result = verify_log()
    assert result.ok and result.checked == 6


@pytest.mark.parametrize(
    "payload",
    [
        {"step": "s"},
        {"pipeline": "bad name!", "step": "s"},
        {"pipeline": "p", "step": "s", "context": {"step": "not-an-object"}},
        {"pipeline": "p", "step": "s", "context": {"blob": "x" * 70_000}},
    ],
)
def test_invalid_requests_are_rejected_and_not_logged(client, active_lending, payload):
    assert client.post("/v1/gate", payload, format="json").status_code == 400
    assert DecisionRecord.objects.count() == 0
