"""Judging pipeline steps and logging the result.

The pipeline decides, step by step, whether PACT is a gate or a watcher:

* gate: the pipeline asks before the step runs and must obey the outcome;
* watch: the pipeline reports a step it has already run, and PACT records
  whether policy would have allowed it.

Both modes evaluate the same active policies and write to the same log.

Before evaluation the step's context is scanned for personal data. Detected
classes are added to ``data.classes`` so policy rules see them even when the
pipeline did not declare them. The log only ever stores the redacted context:
it is append-only, so anything written to it can never be removed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pact.boundary import classes_found, scan_and_redact
from pact.policy import DENY, evaluate
from pact_service.ledger.models import DecisionRecord
from pact_service.ledger.services import append_decision
from pact_service.policies.services import active_policies, check_registry

NO_POLICY_REASON = "no active policy: PACT fails closed for gated steps"


@dataclass(frozen=True)
class Judgement:
    record: DecisionRecord
    detected_classes: list[str] = field(default_factory=list)

    @property
    def outcome(self) -> str:
        return self.record.outcome

    @property
    def allowed(self) -> bool:
        return self.record.outcome == "allow"


def _engine_context(
    pipeline: str, step: str, run_id: str, context: dict[str, Any], detected: list[str]
) -> dict:
    step_info = context.get("step")
    step_info = dict(step_info) if isinstance(step_info, dict) else {}
    step_info["name"] = step
    data = context.get("data")
    data = dict(data) if isinstance(data, dict) else {}
    declared = data.get("classes")
    declared = [str(c) for c in declared] if isinstance(declared, list) else []
    data["classes"] = sorted(set(declared) | set(detected))
    data["detected_classes"] = detected
    return {**context, "pipeline": pipeline, "run_id": run_id, "step": step_info, "data": data}


def judge(
    *, mode: str, pipeline: str, step: str, context: dict[str, Any], run_id: str = ""
) -> Judgement:
    redacted, findings = scan_and_redact(context)
    detected = classes_found(findings)
    logged_context = {**redacted, "pact_boundary": [f.as_dict() for f in findings]}

    policies = active_policies()
    if not policies:
        outcome = DENY if mode == DecisionRecord.Mode.GATE else DecisionRecord.Outcome.RECORDED
        record = append_decision(
            pipeline=pipeline,
            step=step,
            run_id=run_id,
            mode=mode,
            outcome=outcome,
            reasons=[NO_POLICY_REASON] if outcome == DENY else ["no active policy"],
            context=logged_context,
        )
        return Judgement(record, detected)

    decision = evaluate(
        policies, _engine_context(pipeline, step, run_id, context, detected), check_registry()
    )
    record = append_decision(
        pipeline=pipeline,
        step=step,
        run_id=run_id,
        mode=mode,
        outcome=decision.outcome,
        reasons=decision.reasons,
        evaluations=[evaluation.as_dict() for evaluation in decision.evaluations],
        context=logged_context,
        policy_version=decision.policy_version,
    )
    return Judgement(record, detected)
