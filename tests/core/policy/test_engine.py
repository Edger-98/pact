import textwrap

import pytest

from pact.policy import CheckRegistry, CheckResult, evaluate, load_policy

LENDING = load_policy(
    textwrap.dedent(
        """
        policy: lending-baseline
        version: "2026.12.1"
        rules:
          - id: no-ssn-to-external
            when:
              all:
                - {field: data.classes, op: contains, value: ssn}
                - {field: destination.zone, op: eq, value: external}
            effect: deny
            reason: SSNs may not leave the bank.
          - id: large-batch-review
            when: {field: data.rows, op: gt, value: 10000}
            effect: require_review
            reason: Large exports need a second pair of eyes.
          - id: credit-model-approved
            when: {field: step.kind, op: eq, value: inference}
            check: model_is_approved
            params: {approved: [credit-risk-v7]}
            effect: deny
        """
    )
)


@pytest.fixture
def registry():
    registry = CheckRegistry()

    @registry.register("model_is_approved")
    def model_is_approved(context, params):
        model_id = context.get("model", {}).get("id")
        return CheckResult(model_id in params["approved"], f"model {model_id} is not approved")

    return registry


def by_rule(decision):
    return {e.rule: e for e in decision.evaluations}


def test_clean_step_is_allowed_and_every_rule_is_recorded(registry):
    context = {
        "step": {"kind": "inference"},
        "model": {"id": "credit-risk-v7"},
        "data": {"rows": 5},
    }
    decision = evaluate([LENDING], context, registry)
    assert decision.allowed
    assert decision.reasons == []
    statuses = {rule: e.status for rule, e in by_rule(decision).items()}
    assert statuses == {
        "no-ssn-to-external": "skipped",
        "large-batch-review": "skipped",
        "credit-model-approved": "passed",
    }
    assert by_rule(decision)["credit-model-approved"].source == "python"
    assert decision.policy_version == "lending-baseline@2026.12.1"


def test_yaml_rule_denies(registry):
    context = {"data": {"classes": ["ssn"], "rows": 3}, "destination": {"zone": "external"}}
    decision = evaluate([LENDING], context, registry)
    assert decision.outcome == "deny"
    assert decision.reasons == ["lending-baseline/no-ssn-to-external: SSNs may not leave the bank."]


def test_python_check_denies_with_its_own_reason(registry):
    context = {"step": {"kind": "inference"}, "model": {"id": "shadow-model"}}
    decision = evaluate([LENDING], context, registry)
    assert decision.outcome == "deny"
    assert "model shadow-model is not approved" in decision.reasons[0]


def test_deny_beats_review(registry):
    context = {
        "data": {"classes": ["ssn"], "rows": 50000},
        "destination": {"zone": "external"},
    }
    decision = evaluate([LENDING], context, registry)
    assert decision.outcome == "deny"
    assert len(decision.reasons) == 2


def test_review_when_nothing_denies(registry):
    decision = evaluate([LENDING], {"data": {"rows": 50000}}, registry)
    assert decision.outcome == "require_review"


def test_unregistered_or_crashing_checks_fail_closed():
    crashing = CheckRegistry()
    crashing.register("model_is_approved")(lambda c, p: 1 / 0)
    context = {"step": {"kind": "inference"}, "model": {"id": "credit-risk-v7"}}

    for registry in (CheckRegistry(), crashing):
        decision = evaluate([LENDING], context, registry)
        evaluation = by_rule(decision)["credit-model-approved"]
        assert decision.outcome == "deny"
        assert evaluation.status == "error"


def test_a_python_check_alone_cannot_allow_under_default_deny(registry):
    strict = load_policy(
        textwrap.dedent(
            """
            policy: strict
            version: "1"
            default: deny
            rules:
              - id: approved-model-only
                check: model_is_approved
                params: {approved: [credit-risk-v7]}
                effect: deny
              - id: allow-scoring
                when: {field: step.kind, op: eq, value: inference}
                effect: allow
            """
        )
    )
    approved = {"model": {"id": "credit-risk-v7"}}
    # The check passes, but no YAML rule allowed the step, so default deny holds.
    assert evaluate([strict], approved, registry).outcome == "deny"
    # With the YAML allow and the passing check, the step goes through.
    assert evaluate([strict], {**approved, "step": {"kind": "inference"}}, registry).allowed
    # The YAML allow cannot overrule a failing check.
    shadow = {"model": {"id": "shadow"}, "step": {"kind": "inference"}}
    assert evaluate([strict], shadow, registry).outcome == "deny"


def test_every_policy_is_applied_and_the_strictest_wins(registry):
    team = load_policy(
        'policy: team\nversion: "3"\nrules:\n'
        "  - {id: no-weekend-deploys, when: {field: calendar.weekend, op: eq, value: true},"
        " effect: require_review, reason: weekend}\n"
    )
    decision = evaluate([LENDING, team], {"calendar": {"weekend": True}}, registry)
    assert decision.outcome == "require_review"
    assert [p["id"] for p in decision.policies] == ["lending-baseline", "team"]
    assert decision.policy_version == "lending-baseline@2026.12.1,team@3"


def test_needs_at_least_one_policy():
    with pytest.raises(ValueError):
        evaluate([], {})


def test_evaluations_name_the_python_check():
    from pact.checks import default_registry
    from pact.policy import load_policy

    policy = load_policy(
        """
policy: p
version: "1"
rules:
  - {id: yaml-rule, when: {field: x, op: eq, value: 1}, effect: deny}
  - {id: py-rule, check: pact.no_protected_features, params: {protected: [age]}, effect: deny}
""",
        registry=default_registry(),
    )
    decision = evaluate([policy], {"model": {"features": []}}, default_registry())
    checks = {e.rule: e.as_dict()["check"] for e in decision.evaluations}
    assert checks == {"yaml-rule": None, "py-rule": "pact.no_protected_features"}
