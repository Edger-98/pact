"""A toy loan underwriting pipeline that runs every risky step through PACT.

It shows the four things PACT does for a lender:

1. gates model scoring, so only an approved model with clean features runs;
2. stops an applicant's SSN from going to a partner, and lets the pipeline
   redact it and try again;
3. blocks an adverse action notice that has no reasons (ECOA / Reg B);
4. records everything in a hash-chained log and builds an evidence report.

Run it against a PACT service (see README.md in this folder):

    PACT_URL=http://localhost:8000 PACT_API_KEY=pact_... python examples/loan_demo/pipeline.py

The scoring is a made-up formula; the point is the controls around it.
"""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

from pact.client import PactClient, StepDenied

PIPELINE = "consumer-loans"
POLICY = Path(__file__).resolve().parents[2] / "policies" / "examples" / "lending-baseline.yaml"
MODEL = {"id": "credit-risk-v7", "version": "7.2", "features": ["income", "dti", "utilization"]}

# Synthetic applicants. The SSNs are well-formed but made up.
APPLICANTS = [
    {
        "name": "Ada Moreno",
        "email": "ada.moreno@example.com",
        "ssn": "123-45-6789",
        "income": 98000,
        "dti": 0.21,
        "utilization": 0.18,
    },
    {
        "name": "Ben Okafor",
        "email": "ben.okafor@example.com",
        "ssn": "234-56-7890",
        "income": 41000,
        "dti": 0.52,
        "utilization": 0.91,
    },
]


def score(applicant: dict) -> float:
    return round(
        0.5 * min(applicant["income"] / 100000, 1)
        + 0.3 * (1 - applicant["dti"])
        + 0.2 * (1 - applicant["utilization"]),
        3,
    )


def underwrite(pact: PactClient, applicant: dict, say=print) -> str:
    run_id = f"app-{uuid.uuid4().hex[:8]}"
    say(f"\n{applicant['name']} ({run_id})")

    # 1. Scoring is gated: the model must be registered and use no protected attributes.
    pact.require(
        PIPELINE,
        "score_applicant",
        {
            "step": {"kind": "inference"},
            "model": MODEL,
            # Every step that touches classified data says where it goes; PACT
            # denies one that doesn't.
            "data": {"classes": ["income"]},
            "destination": {"zone": "internal"},
        },
        run_id=run_id,
    )
    result = score(applicant)
    say(f"  scored {result} with {MODEL['id']}: allowed")

    # 2. The bureau check sends the record to a partner. PACT finds the SSN and stops it.
    record = {k: applicant[k] for k in ("name", "email", "ssn")}
    try:
        pact.require(
            PIPELINE,
            "bureau_check",
            {
                "step": {"kind": "export"},
                "data": {"record": record},
                "destination": {"zone": "partner"},
            },
            run_id=run_id,
        )
        say("  bureau check: allowed")
    except StepDenied as denied:
        say(f"  bureau check: denied ({'; '.join(denied.decision.reasons)})")
        cleaned, found = pact.redact(record)
        say(f"  redacted {', '.join(found)} and tried again")
        pact.require(
            PIPELINE,
            "bureau_check",
            {
                "step": {"kind": "export"},
                "data": {"record": cleaned},
                "destination": {"zone": "partner"},
            },
            run_id=run_id,
        )
        say("  bureau check with redacted record: allowed")

    approved = result >= 0.6
    if approved:
        pact.watch(
            PIPELINE,
            "send_approval",
            {"step": {"kind": "notification"}, "decision": {"type": "approval"}},
            run_id=run_id,
        )
        say("  approved; approval notice recorded")
        return "approved"

    # 3. A decline needs an adverse action notice with reasons. The first draft has none.
    notice = {"step": {"kind": "notification"}, "decision": {"type": "adverse_action"}}
    try:
        pact.require(PIPELINE, "send_adverse_action", notice, run_id=run_id)
    except StepDenied as denied:
        say(f"  adverse action notice: denied ({'; '.join(denied.decision.reasons)})")
    notice["decision"].update(
        has_explanation=True, reasons=["debt-to-income ratio too high", "high credit utilization"]
    )
    pact.require(PIPELINE, "send_adverse_action", notice, run_id=run_id)
    say("  adverse action notice with reasons: allowed")
    return "declined"


def challenger_model(pact: PactClient, say=print) -> None:
    # 4. Someone tries an unregistered model that also uses age. Both checks deny it.
    try:
        pact.require(
            PIPELINE,
            "score_applicant",
            {
                "step": {"kind": "inference"},
                "model": {"id": "challenger-v1", "features": ["income", "age"]},
            },
        )
    except StepDenied as denied:
        say("\nchallenger model: denied")
        for reason in denied.decision.reasons:
            say(f"  {reason}")


def run(pact: PactClient, *, upload_policy: bool = True, say=print) -> dict:
    if upload_policy:
        pact.upload_policy(POLICY.read_text(), activate=True)
        say(f"policy {POLICY.name} uploaded and active")
    outcomes = {a["name"]: underwrite(pact, a, say) for a in APPLICANTS}
    challenger_model(pact, say)

    chain = pact.verify_log()
    say(f"\ndecision log: {chain['checked']} records, chain intact: {chain['ok']}")
    report = pact.evidence_report()
    say(
        f"evidence report: {report['summary']['decisions']} decisions, "
        f"{report['flagged_total']} denied or sent for review"
    )
    return {"outcomes": outcomes, "chain_ok": chain["ok"], "report": report}


def main() -> int:
    url, key = os.environ.get("PACT_URL"), os.environ.get("PACT_API_KEY")
    if not url or not key:
        print("Set PACT_URL and PACT_API_KEY (a key with gate, watch, read and admin scopes).")
        return 2
    pact = PactClient(url, key)
    run(pact)
    if "--report" in sys.argv:
        Path("evidence-report.md").write_text(pact.evidence_report(markdown=True))
        print("wrote evidence-report.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
