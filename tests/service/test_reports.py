import json

import pytest
from django.core.management import CommandError, call_command
from django.db import connection

from pact_service.ledger.models import DecisionRecord
from pact_service.policies.services import save_policy

TABLE = DecisionRecord._meta.db_table

pytestmark = pytest.mark.django_db


@pytest.fixture
def populated(api_client, lending_source):
    save_policy(lending_source, activate=True)
    client = api_client("gate", "watch")
    steps = [
        (
            "gate",
            {
                "step": {"kind": "inference"},
                "model": {"id": "credit-risk-v7", "features": ["income"]},
            },
        ),
        ("gate", {"data": {"note": "SSN 123-45-6789"}, "destination": {"zone": "partner"}}),
        ("watch", {"step": {"kind": "inference"}, "model": {"id": "x", "features": ["age"]}}),
    ]
    for mode, context in steps:
        client.post(
            f"/v1/{mode}", {"pipeline": "loans", "step": "s", "context": context}, format="json"
        )


def test_report_endpoint_json(api_client, populated):
    body = api_client("read").get("/v1/reports/evidence").json()
    assert body["summary"]["decisions"] == 3
    assert body["summary"]["chain_ok"] is True
    controls = {c["id"]: c for c in body["controls"]}
    assert controls["PACT-DATA-1"]["facts"]["findings_by_class"] == {"ssn": 1}
    assert controls["PACT-DATA-2"]["facts"]["boundary_checks"]["triggered"] == 1
    assert controls["PACT-POL-1"]["facts"]["active_policies"][0]["policy_id"] == "lending-baseline"
    assert controls["PACT-ACC-1"]["facts"] == {"active": 2, "revoked": 0}
    assert body["flagged_total"] == 2


def test_report_endpoint_markdown(api_client, populated):
    response = api_client("read").get("/v1/reports/evidence", {"format": "md"})
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/markdown")
    assert response.content.decode().startswith("# PACT evidence report")


def test_report_window(api_client, populated):
    body = api_client("read").get("/v1/reports/evidence", {"since": "2099-01-01T00:00:00Z"}).json()
    assert body["summary"]["decisions"] == 0
    assert body["window"]["since"] == "2099-01-01T00:00:00.000000Z"


def test_report_rejects_a_naive_time(api_client):
    response = api_client("read").get("/v1/reports/evidence", {"since": "2026-12-01T00:00:00"})
    assert response.status_code == 400


def test_report_needs_read_scope(api_client):
    assert api_client("gate").get("/v1/reports/evidence").status_code == 403


def test_command(populated, capsys):
    call_command("pact_evidence_report", "--format", "json")
    report = json.loads(capsys.readouterr().out)
    assert report["summary"]["decisions"] == 3
    call_command("pact_evidence_report")
    assert "## OMB M-25-21" in capsys.readouterr().out


@pytest.mark.skipif(connection.vendor != "postgresql", reason="needs Postgres trigger control")
def test_command_fails_when_the_chain_is_broken(populated, capsys):
    with connection.cursor() as cursor:
        cursor.execute(
            "ALTER TABLE pact_ledger_decisionrecord DISABLE TRIGGER pact_ledger_no_update_delete"
        )
        cursor.execute("UPDATE pact_ledger_decisionrecord SET outcome = 'allow' WHERE seq = 2")
        cursor.execute(
            "ALTER TABLE pact_ledger_decisionrecord ENABLE TRIGGER pact_ledger_no_update_delete"
        )
    with pytest.raises(CommandError, match="failed chain verification"):
        call_command("pact_evidence_report")
    assert "FAILED verification" in capsys.readouterr().out
