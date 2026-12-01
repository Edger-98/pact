import pytest

from pact.evidence import build_report, render_markdown


def record(seq, **fields):
    base = {
        "seq": seq,
        "recorded_at": f"2026-12-01T10:00:0{seq}.000000Z",
        "pipeline": "consumer-loans",
        "run_id": "",
        "step": "score",
        "mode": "gate",
        "outcome": "allow",
        "reasons": [],
        "evaluations": [],
        "context": {},
        "policy_version": "lending-baseline@2026.12.1",
    }
    return {**base, **fields}


RECORDS = [
    record(1),
    record(
        2,
        outcome="deny",
        reasons=["lending-baseline/data-boundary: ssn may not go to partner"],
        evaluations=[
            {"rule": "data-boundary", "check": "pact.data_boundary", "status": "triggered"},
            {
                "rule": "credit-model-in-register",
                "check": "pact.model_in_register",
                "status": "passed",
            },
        ],
        context={"pact_boundary": [{"data_class": "ssn", "path": "data.note", "how": "pattern"}]},
    ),
    record(3, mode="watch", outcome="require_review", reasons=["needs review"]),
    record(4, outcome="deny", reasons=["no active policy: PACT fails closed"], policy_version=""),
]
OK = {"ok": True, "checked": 4, "head_hash": "ab" * 32, "first_bad_seq": None}


@pytest.fixture
def report():
    return build_report(
        RECORDS,
        verification=OK,
        since="2026-12-01T00:00:00Z",
        until=None,
        generated_at="2026-12-02T00:00:00.000000Z",
        policies=[{"policy_id": "lending-baseline", "version": "2026.12.1", "digest": "sha256:x"}],
        api_keys={"active": 2, "revoked": 1},
    )


def controls(report):
    return {c["id"]: c for c in report["controls"]}


def test_summary(report):
    assert report["summary"] == {
        "decisions": 4,
        "by_mode": {"gate": 3, "watch": 1},
        "by_outcome": {"allow": 1, "deny": 2, "require_review": 1},
        "by_pipeline": {"consumer-loans": 4},
        "chain_ok": True,
    }


def test_control_facts(report):
    c = controls(report)
    assert c["PACT-POL-2"]["facts"]["denied_because_no_policy"] == 1
    assert c["PACT-WATCH-1"]["facts"]["violations"] == 1
    assert c["PACT-DATA-1"]["facts"] == {
        "steps_with_personal_data": 1,
        "findings_by_class": {"ssn": 1},
    }
    assert c["PACT-DATA-2"]["facts"]["boundary_checks"]["triggered"] == 1
    assert c["PACT-MODEL-1"]["facts"]["register_checks"]["passed"] == 1
    assert c["PACT-FAIR-1"]["status"] == "no activity in window"
    assert c["PACT-ACC-1"]["facts"] == {"active": 2, "revoked": 1}
    assert c["PACT-LOG-1"]["status"] == "operating"


def test_framework_view_lists_the_controls_behind_each_item(report):
    nist = {item["id"]: item for item in report["frameworks"]["NIST AI RMF 1.0"]}
    assert {c["control"] for c in nist["MS 2.10"]["controls"]} == {"PACT-DATA-1", "PACT-DATA-2"}
    assert all(c["coverage"] == "covered" for c in nist["MS 2.10"]["controls"])
    omb = {(item["id"], item["summary"][:2]) for item in report["frameworks"]["OMB M-25-21"]}
    assert ("App. 4(a)", "AI") in omb


def test_flagged_decisions(report):
    assert [d["seq"] for d in report["flagged_decisions"]] == [2, 3, 4]
    assert report["flagged_total"] == 3


def test_tampering_shows(report):
    bad = build_report(
        RECORDS,
        verification={"ok": False, "checked": 2, "first_bad_seq": 3},
        since=None,
        until=None,
        generated_at="now",
    )
    assert controls(bad)["PACT-LOG-1"]["status"].startswith("failed")
    assert "FAILED verification" in render_markdown(bad)


def test_markdown(report):
    text = render_markdown(report)
    assert text.startswith("# PACT evidence report")
    assert "| PACT-DATA-1 Personal data detection and redaction | operating |" in text
    assert "## NIST AI RMF 1.0" in text and "## OMB M-25-21" in text
    assert "| 2 | 2026-12-01T10:00:02.000000Z | consumer-loans / score | gate | deny |" in text


def test_empty_window():
    report = build_report([], verification=OK, since=None, until=None, generated_at="now")
    assert report["summary"]["decisions"] == 0
    assert "None in this window." in render_markdown(report)
