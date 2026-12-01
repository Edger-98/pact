"""Judging pipeline steps and logging the result.

The pipeline decides, step by step, whether PACT is a gate or a watcher:

* gate: the pipeline asks before the step runs and must obey the outcome;
* watch: the pipeline reports a step it has already run, and PACT records
  whether policy would have allowed it.

Both modes evaluate the same active policies and write to the same log.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pact.policy import DENY, evaluate
from pact_service.ledger.models import DecisionRecord
from pact_service.ledger.services import append_decision
from pact_service.policies.services import active_policies, check_registry

NO_POLICY_REASON = "no active policy: PACT fails closed for gated steps"


@dataclass(frozen=True)
class Judgement:
    record: DecisionRecord

    @property
    def outcome(self) -> str:
        return self.record.outcome

    @property
    def allowed(self) -> bool:
        return self.record.outcome == "allow"


def _engine_context(pipeline: str, step: str, run_id: str, context: dict[str, Any]) -> dict:
    step_info = context.get("step")
    step_info = dict(step_info) if isinstance(step_info, dict) else {}
    step_info["name"] = step
    return {**context, "pipeline": pipeline, "run_id": run_id, "step": step_info}


def judge(
    *, mode: str, pipeline: str, step: str, context: dict[str, Any], run_id: str = ""
) -> Judgement:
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
            context=context,
        )
        return Judgement(record)

    decision = evaluate(
        policies, _engine_context(pipeline, step, run_id, context), check_registry()
    )
    record = append_decision(
        pipeline=pipeline,
        step=step,
        run_id=run_id,
        mode=mode,
        outcome=decision.outcome,
        reasons=decision.reasons,
        evaluations=[evaluation.as_dict() for evaluation in decision.evaluations],
        context=context,
        policy_version=decision.policy_version,
    )
    return Judgement(record)
