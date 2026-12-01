from pathlib import Path

import pytest

from pact.checks import default_registry
from pact.policy import evaluate, load_policy

POLICY_PATH = Path(__file__).parents[3] / "policies" / "examples" / "lending-baseline.yaml"


@pytest.fixture(scope="module")
def registry():
    return default_registry()


@pytest.fixture(scope="module")
def policy(registry):
    return load_policy(POLICY_PATH.read_text(), registry=registry)


def scoring_step(**model):
    return {
        "step": {"kind": "inference", "name": "score_applicant"},
        "model": {"id": "credit-risk-v7", "features": ["income", "dti", "utilization"], **model},
    }


def test_example_policy_loads_with_the_built_in_checks(policy):
    assert policy.id == "lending-baseline"
    assert len(policy.rules) == 6


def test_approved_model_with_clean_features_is_allowed(policy, registry):
    assert evaluate([policy], scoring_step(), registry).allowed


def test_unregistered_model_is_denied(policy, registry):
    decision = evaluate([policy], scoring_step(id="challenger-v1"), registry)
    assert decision.outcome == "deny"
    assert "not in the approved model register" in decision.reasons[0]


def test_protected_feature_is_denied(policy, registry):
    decision = evaluate([policy], scoring_step(features=["income", "Age"]), registry)
    assert decision.outcome == "deny"
    assert "protected attributes used as features: age" in decision.reasons[0]


def test_missing_feature_list_fails_closed(policy, registry):
    step = scoring_step()
    del step["model"]["features"]
    assert evaluate([policy], step, registry).outcome == "deny"


def test_adverse_action_without_reasons_is_denied(policy, registry):
    step = {"step": {"kind": "notification"}, "decision": {"type": "adverse_action"}}
    assert evaluate([policy], step, registry).outcome == "deny"
    step["decision"]["has_explanation"] = True
    assert evaluate([policy], step, registry).allowed


def test_bulk_personal_export_needs_review(policy, registry):
    step = {
        "step": {"kind": "export"},
        "data": {"classes": ["income"], "rows": 25000},
        "destination": {"zone": "internal"},
    }
    assert evaluate([policy], step, registry).outcome == "require_review"


def test_data_boundary_per_destination(policy, registry):
    step = {
        "step": {"kind": "export"},
        "data": {"classes": ["email", "income"], "rows": 10},
        "destination": {"zone": "partner"},
    }
    assert evaluate([policy], step, registry).allowed
    step["data"]["classes"].append("account_number")
    decision = evaluate([policy], step, registry)
    assert decision.outcome == "deny"
    assert decision.reasons == [
        "lending-baseline/data-boundary: account_number may not go to partner"
    ]


def test_ssn_to_partner_trips_the_rule_and_the_check(policy, registry):
    step = {"data": {"classes": ["ssn"]}, "destination": {"zone": "partner"}}
    decision = evaluate([policy], step, registry)
    assert decision.outcome == "deny"
    triggered = {e.rule for e in decision.evaluations if e.status == "triggered"}
    assert triggered == {"no-ssn-outside-bank", "data-boundary"}
