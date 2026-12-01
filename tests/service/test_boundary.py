import pytest

from pact_service.ledger.models import DecisionRecord
from pact_service.ledger.services import verify_log
from pact_service.policies.services import save_policy

pytestmark = pytest.mark.django_db


@pytest.fixture
def client(api_client):
    return api_client("gate", "watch")


@pytest.fixture
def active_lending(lending_source):
    return save_policy(lending_source, activate=True)


def export(zone, sample, classes=()):
    return {
        "pipeline": "consumer-loans",
        "step": "send_to_bureau",
        "context": {
            "step": {"kind": "export"},
            "data": {"classes": list(classes), "rows": 1, "sample": sample},
            "destination": {"zone": zone},
        },
    }


def test_undeclared_ssn_is_detected_and_blocked(client, active_lending):
    sample = {"applicant": "Jo", "note": "SSN 123-45-6789"}
    body = client.post("/v1/gate", export("partner", sample), format="json").json()
    assert body["allowed"] is False
    assert body["detected_classes"] == ["ssn"]
    assert any("no-ssn-outside-bank" in reason for reason in body["reasons"])


def test_the_log_never_holds_the_raw_value(client, active_lending):
    sample = {"note": "SSN 123-45-6789", "account_number": "00012345678"}
    body = client.post("/v1/gate", export("internal", sample), format="json").json()
    assert body["allowed"] is True
    record = DecisionRecord.objects.get(seq=body["decision_id"])
    assert "6789" not in str(record.context) and "00012345678" not in str(record.context)
    assert record.context["data"]["sample"] == {
        "note": "SSN [REDACTED:ssn]",
        "account_number": "[REDACTED:account_number]",
    }
    assert record.context["pact_boundary"] == [
        {"data_class": "ssn", "path": "data.sample.note", "how": "pattern"},
        {"data_class": "account_number", "path": "data.sample.account_number", "how": "field_name"},
    ]
    assert verify_log().ok


def test_redaction_also_applies_without_a_policy(client):
    body = client.post(
        "/v1/watch", export("internal", "card 4111111111111111"), format="json"
    ).json()
    assert body["outcome"] == "recorded"
    record = DecisionRecord.objects.get(seq=body["decision_id"])
    assert record.context["data"]["sample"] == "card [REDACTED:card_number]"


def test_declared_classes_still_count(client, active_lending):
    body = client.post(
        "/v1/gate", export("partner", {}, classes=["account_number"]), format="json"
    ).json()
    assert body["allowed"] is False
    assert body["detected_classes"] == []


@pytest.mark.parametrize(
    "context",
    [
        {"data": "ssn"},
        {"pact_boundary": []},
    ],
)
def test_invalid_contexts_are_rejected(client, context):
    response = client.post(
        "/v1/gate", {"pipeline": "p", "step": "s", "context": context}, format="json"
    )
    assert response.status_code == 400


def test_deeply_nested_context_is_rejected(client):
    context: dict = {}
    cursor = context
    for _ in range(40):
        cursor["x"] = {}
        cursor = cursor["x"]
    response = client.post(
        "/v1/gate", {"pipeline": "p", "step": "s", "context": context}, format="json"
    )
    assert response.status_code == 400


def test_redact_endpoint(client):
    response = client.post(
        "/v1/redact",
        {"data": {"to": "jo@example.com", "routing": "021000021", "amount": 120}},
        format="json",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["data"] == {
        "to": "[REDACTED:email]",
        "routing": "[REDACTED:routing_number]",
        "amount": 120,
    }
    assert body["detected_classes"] == ["email", "routing_number"]
    assert DecisionRecord.objects.count() == 0


def test_redact_needs_the_gate_scope(api_client):
    reader = api_client("read")
    assert reader.post("/v1/redact", {"data": "x"}, format="json").status_code == 403
