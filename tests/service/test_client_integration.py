"""The Python client against the real service, with HTTP routed through Django's test client."""

import importlib.util
from pathlib import Path

import pytest

from pact.client import StepDenied
from pact_service.ledger.models import DecisionRecord
from pact_service.policies.services import save_policy

pytestmark = pytest.mark.django_db

DEMO = Path(__file__).parents[2] / "examples" / "loan_demo" / "pipeline.py"


@pytest.fixture
def pact(pact_client):
    return pact_client("gate", "watch", "read")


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


def test_loan_demo_runs_end_to_end(pact_client, settings):
    settings.PACT_CODE_COMMIT = "d" * 40
    spec = importlib.util.spec_from_file_location("loan_demo", DEMO)
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)

    lines = []
    result = demo.run(pact_client("gate", "watch", "read", "admin"), say=lines.append)
    output = "\n".join(lines)

    assert result["outcomes"] == {"Ada Moreno": "approved", "Ben Okafor": "declined"}
    assert result["chain_ok"] is True
    assert "bureau check: denied" in output and "redacted email, ssn" in output
    assert "adverse action notice: denied" in output
    assert "challenger model: denied" in output
    assert not any("123-45-6789" in str(r.context) for r in DecisionRecord.objects.all())
    controls = {c["id"]: c["status"] for c in result["report"]["controls"]}
    assert all(status == "operating" for status in controls.values()), controls
    assert result["report"]["gaps"] == []
    assert {r.code_commit for r in DecisionRecord.objects.all()} == {"d" * 40}
