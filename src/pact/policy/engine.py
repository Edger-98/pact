"""Evaluating a step against policies.

Every rule in every policy is evaluated; nothing short-circuits, so the
decision record always shows the full picture. Results combine deny-wins:

1. any rule that denies makes the decision ``deny``;
2. otherwise any rule that asks for review makes it ``require_review``;
3. otherwise the step is allowed, unless a ``default: deny`` policy had no
   rule that allowed it.

A Python check that raises, returns something odd, or is not registered is
recorded as an error and counts as a deny. PACT fails closed.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .checks import CheckRegistry
from .model import Policy, Rule

logger = logging.getLogger(__name__)

ALLOW = "allow"
DENY = "deny"
REQUIRE_REVIEW = "require_review"
_RANK = {ALLOW: 0, REQUIRE_REVIEW: 1, DENY: 2}


@dataclass(frozen=True)
class RuleEvaluation:
    policy: str
    rule: str
    source: str  # "yaml" for a condition-only rule, "python" when a check ran
    status: str  # "triggered", "passed", "skipped" or "error"
    effect: str | None = None
    reason: str = ""
    check: str | None = None  # the Python check's name, when the rule calls one

    def as_dict(self) -> dict[str, Any]:
        return {
            "policy": self.policy,
            "rule": self.rule,
            "source": self.source,
            "check": self.check,
            "status": self.status,
            "effect": self.effect,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class Decision:
    outcome: str
    reasons: list[str]
    evaluations: list[RuleEvaluation]
    policies: list[dict[str, str]] = field(default_factory=list)

    @property
    def allowed(self) -> bool:
        return self.outcome == ALLOW

    @property
    def policy_version(self) -> str:
        """A compact label of every policy version that judged this step."""
        return ",".join(f"{p['id']}@{p['version']}" for p in self.policies)


def _evaluate_rule(
    policy: Policy, rule: Rule, context: Mapping[str, Any], registry: CheckRegistry
) -> RuleEvaluation:
    source = "python" if rule.check else "yaml"

    def result(status: str, effect: str | None = None, reason: str = "") -> RuleEvaluation:
        return RuleEvaluation(policy.id, rule.id, source, status, effect, reason, rule.check)

    try:
        applies = rule.when.evaluate(context) if rule.when else True
    except Exception as exc:
        logger.exception("condition failed in %s/%s", policy.id, rule.id)
        return result("error", DENY, f"condition error: {type(exc).__name__}")

    if not rule.check:
        if applies:
            return result("triggered", rule.effect, rule.reason or rule.description or rule.id)
        return result("skipped")

    if not applies:
        return result("skipped")
    if rule.check not in registry:
        return result("error", DENY, f"check {rule.check!r} is not registered")
    try:
        outcome = registry.run(rule.check, context, rule.params)
    except Exception as exc:
        logger.exception("check %s failed in %s/%s", rule.check, policy.id, rule.id)
        return result("error", DENY, f"check {rule.check!r} raised {type(exc).__name__}")
    if outcome.passed:
        return result("passed")
    reason = outcome.reason or rule.reason or f"check {rule.check} failed"
    return result("triggered", rule.effect, reason)


def _policy_outcome(policy: Policy, evaluations: list[RuleEvaluation]) -> tuple[str, list[str]]:
    effects = [e.effect for e in evaluations if e.effect]
    reasons = [
        f"{e.policy}/{e.rule}: {e.reason}"
        for e in evaluations
        if e.effect in (DENY, REQUIRE_REVIEW)
    ]
    if DENY in effects:
        return DENY, reasons
    if REQUIRE_REVIEW in effects:
        return REQUIRE_REVIEW, reasons
    if policy.default == ALLOW or ALLOW in effects:
        return ALLOW, reasons
    return DENY, [f"{policy.id}: no rule allowed this step and the policy denies by default"]


def evaluate(
    policies: Iterable[Policy],
    context: Mapping[str, Any],
    registry: CheckRegistry | None = None,
) -> Decision:
    """Judge one pipeline step against every policy."""
    policies = list(policies)
    if not policies:
        raise ValueError("evaluate() needs at least one policy")
    registry = registry or CheckRegistry()

    outcome = ALLOW
    reasons: list[str] = []
    evaluations: list[RuleEvaluation] = []
    for policy in policies:
        policy_evals = [_evaluate_rule(policy, rule, context, registry) for rule in policy.rules]
        policy_result, policy_reasons = _policy_outcome(policy, policy_evals)
        evaluations.extend(policy_evals)
        reasons.extend(policy_reasons)
        if _RANK[policy_result] > _RANK[outcome]:
            outcome = policy_result

    return Decision(
        outcome=outcome,
        reasons=reasons,
        evaluations=evaluations,
        policies=[{"id": p.id, "version": p.version, "digest": p.digest} for p in policies],
    )
