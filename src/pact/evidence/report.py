"""Build an evidence report from decision log records.

The report answers an auditor's questions for a time window: which PACT
controls ran, what they did, whether the log is intact, and which NIST AI
RMF and OMB M-25-21 items that evidence speaks to. It works on plain
records (the export format of the decision log), so it can be built inside
the service or offline from an exported log.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any

from pact.build_info import UNKNOWN_COMMIT, is_known

from .catalog import CONTROLS, REFERENCES

REPORT_VERSION = 2
SAMPLE_LIMIT = 20

BOUNDARY_CHECK = "pact.data_boundary"
MODEL_CHECK = "pact.model_in_register"
FEATURE_CHECK = "pact.no_protected_features"
NO_POLICY_PREFIX = "no active policy"


def _check_counts(records: list[Mapping[str, Any]], check: str) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for record in records:
        for evaluation in record.get("evaluations") or []:
            if evaluation.get("check") == check:
                counts[evaluation.get("status", "unknown")] += 1
    return {status: counts.get(status, 0) for status in ("triggered", "passed", "error")}


def _by(records: Iterable[Mapping[str, Any]], key: str) -> dict[str, int]:
    return dict(sorted(Counter(str(record.get(key, "")) for record in records).items()))


NOT_RECORDED = "not recorded"


def _commit_of(record: Mapping[str, Any]) -> str:
    """The record's commit, ``unknown``, or ``not recorded`` for records logged
    before PACT tracked commits."""
    commit = record.get("code_commit")
    if commit is None:
        return NOT_RECORDED
    return commit if is_known(commit) else UNKNOWN_COMMIT


def code_commit_gap(records: list[Mapping[str, Any]]) -> dict[str, Any] | None:
    """Describe decisions that cannot be traced to a commit, or None if all can."""
    missing = [r for r in records if _commit_of(r) in (UNKNOWN_COMMIT, NOT_RECORDED)]
    if not missing:
        return None
    times = sorted(str(r.get("recorded_at", "")) for r in missing)
    seqs = sorted(int(r["seq"]) for r in missing if r.get("seq") is not None)
    unknown = sum(1 for r in missing if _commit_of(r) == UNKNOWN_COMMIT)
    return {
        "kind": "code_commit_unknown",
        "control": "PACT-CODE-1",
        "decisions": len(missing),
        "recorded_unknown": unknown,
        "logged_before_tracking": len(missing) - unknown,
        "first_recorded_at": times[0],
        "last_recorded_at": times[-1],
        "first_seq": seqs[0] if seqs else None,
        "last_seq": seqs[-1] if seqs else None,
        "why": "These decisions cannot be traced to the code that made them, so the Python "
        "checks they relied on cannot be shown to an auditor. Stamp PACT_CODE_COMMIT into "
        "every build that serves traffic.",
    }


def _control_facts(
    records: list[Mapping[str, Any]],
    verification: Mapping[str, Any],
    policies: list[Mapping[str, Any]],
    api_keys: Mapping[str, int] | None,
) -> dict[str, tuple[dict[str, Any], bool]]:
    """Facts per control, and whether the control was exercised in the window."""
    gate = [r for r in records if r.get("mode") == "gate"]
    watch = [r for r in records if r.get("mode") == "watch"]
    no_policy = [
        r
        for r in records
        if any(str(reason).startswith(NO_POLICY_PREFIX) for reason in r.get("reasons") or [])
    ]
    errors = sum(
        1 for r in records for e in r.get("evaluations") or [] if e.get("status") == "error"
    )
    labels = Counter(r.get("policy_version") or "(none)" for r in records)

    with_findings = [r for r in records if (r.get("context") or {}).get("pact_boundary")]
    classes: Counter[str] = Counter()
    for record in with_findings:
        for finding in record["context"]["pact_boundary"]:
            classes[finding.get("data_class", "unknown")] += 1

    boundary = _check_counts(records, BOUNDARY_CHECK)
    model = _check_counts(records, MODEL_CHECK)
    features = _check_counts(records, FEATURE_CHECK)

    commits = Counter(_commit_of(r) for r in records)
    traced = sum(n for c, n in commits.items() if c not in (UNKNOWN_COMMIT, NOT_RECORDED))

    return {
        "PACT-CODE-1": (
            {
                "decisions_traced_to_a_commit": traced,
                "decisions_with_unknown_commit": commits.get(UNKNOWN_COMMIT, 0),
                "decisions_logged_before_tracking": commits.get(NOT_RECORDED, 0),
                "decisions_by_commit": dict(sorted(commits.items())),
            },
            bool(records),
        ),
        "PACT-POL-1": (
            {
                "active_policies": [
                    {k: p.get(k) for k in ("policy_id", "version", "digest")} for p in policies
                ],
                "decisions_by_policy_version": dict(sorted(labels.items())),
            },
            any(r.get("policy_version") for r in records),
        ),
        "PACT-POL-2": (
            {
                "denied": sum(1 for r in records if r.get("outcome") == "deny"),
                "denied_because_no_policy": sum(1 for r in no_policy if r.get("outcome") == "deny"),
                "check_errors_counted_as_deny": errors,
            },
            bool(records),
        ),
        "PACT-GATE-1": (
            {"gate_decisions": len(gate), "by_outcome": _by(gate, "outcome")},
            bool(gate),
        ),
        "PACT-WATCH-1": (
            {
                "watched_steps": len(watch),
                "violations": sum(
                    1 for r in watch if r.get("outcome") in ("deny", "require_review")
                ),
                "by_outcome": _by(watch, "outcome"),
            },
            bool(watch),
        ),
        "PACT-LOG-1": (
            {
                "records_in_window": len(records),
                "chain_ok": bool(verification.get("ok")),
                "records_verified": verification.get("checked"),
                "head_hash": verification.get("head_hash"),
                "first_bad_seq": verification.get("first_bad_seq"),
            },
            True,
        ),
        "PACT-DATA-1": (
            {
                "steps_with_personal_data": len(with_findings),
                "findings_by_class": dict(sorted(classes.items())),
            },
            bool(records),
        ),
        "PACT-DATA-2": ({"boundary_checks": boundary}, sum(boundary.values()) > 0),
        "PACT-ACC-1": (dict(api_keys or {}), api_keys is not None),
        "PACT-MODEL-1": ({"register_checks": model}, sum(model.values()) > 0),
        "PACT-FAIR-1": ({"feature_checks": features}, sum(features.values()) > 0),
    }


def build_report(
    records: Iterable[Mapping[str, Any]],
    *,
    verification: Mapping[str, Any],
    since: str | None,
    until: str | None,
    generated_at: str,
    policies: Iterable[Mapping[str, Any]] = (),
    api_keys: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    records = list(records)
    facts = _control_facts(records, verification, list(policies), api_keys)
    gaps = [gap for gap in (code_commit_gap(records),) if gap]
    gap_controls = {gap["control"] for gap in gaps}

    controls = []
    by_reference: dict[str, list[dict[str, str]]] = {}
    for control in CONTROLS:
        control_facts, exercised = facts[control.id]
        status = "operating" if exercised else "no activity in window"
        if control.id == "PACT-LOG-1" and not verification.get("ok"):
            status = "failed: chain verification found tampering"
        elif control.id in gap_controls:
            status = "gap: some decisions cannot be traced to code"
        maps_to = []
        for ref, coverage in control.references():
            maps_to.append({"framework": ref.framework, "id": ref.id, "coverage": coverage})
            by_reference.setdefault(ref.key, []).append(
                {"control": control.id, "coverage": coverage, "status": status}
            )
        controls.append(
            {
                "id": control.id,
                "title": control.title,
                "what_pact_does": control.what_pact_does,
                "limits": control.limits,
                "status": status,
                "facts": control_facts,
                "maps_to": maps_to,
            }
        )

    frameworks: dict[str, list[dict[str, Any]]] = {}
    for key, ref in REFERENCES.items():
        frameworks.setdefault(ref.framework, []).append(
            {"id": ref.id, "summary": ref.summary, "controls": by_reference.get(key, [])}
        )

    denied = [r for r in records if r.get("outcome") in ("deny", "require_review")]
    return {
        "report_version": REPORT_VERSION,
        "generated_at": generated_at,
        "window": {"since": since, "until": until},
        "summary": {
            "decisions": len(records),
            "by_mode": _by(records, "mode"),
            "by_outcome": _by(records, "outcome"),
            "by_pipeline": _by(records, "pipeline"),
            "chain_ok": bool(verification.get("ok")),
            "gaps": len(gaps),
        },
        "gaps": gaps,
        "controls": controls,
        "frameworks": frameworks,
        "flagged_decisions": [
            {
                k: r.get(k)
                for k in (
                    "seq",
                    "recorded_at",
                    "pipeline",
                    "step",
                    "mode",
                    "outcome",
                    "reasons",
                    "code_commit",
                )
            }
            for r in denied[:SAMPLE_LIMIT]
        ],
        "flagged_total": len(denied),
        "notes": [
            "Framework summaries are paraphrases. Check ids against NIST AI 100-1 and OMB "
            "M-25-21 before citing them.",
            "'partial' means PACT supplies part of the evidence; people or other tools "
            "do the rest.",
        ],
    }
