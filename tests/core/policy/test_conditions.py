import pytest

from pact.policy.conditions import MISSING, ConditionError, parse_condition, resolve

CONTEXT = {
    "step": {"kind": "export", "name": "send_to_bureau"},
    "data": {"classes": ["ssn", "income"], "rows": 1200},
    "destination": {"zone": "external", "vendor": "acme-credit"},
    "model": {"id": "credit-risk-v7", "auc": 0.81},
    "applicants": [{"state": "CA"}],
}


def holds(raw):
    return parse_condition(raw).evaluate(CONTEXT)


def test_resolve_walks_mappings_and_lists():
    assert resolve(CONTEXT, "destination.zone") == "external"
    assert resolve(CONTEXT, "applicants.0.state") == "CA"
    assert resolve(CONTEXT, "applicants.5.state") is MISSING
    assert resolve(CONTEXT, "data.missing") is MISSING


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ({"field": "step.kind", "op": "eq", "value": "export"}, True),
        ({"field": "step.kind", "op": "ne", "value": "export"}, False),
        ({"field": "destination.zone", "op": "in", "value": ["external", "partner"]}, True),
        ({"field": "destination.zone", "op": "not_in", "value": ["external"]}, False),
        ({"field": "data.classes", "op": "contains", "value": "ssn"}, True),
        ({"field": "data.classes", "op": "not_contains", "value": "ssn"}, False),
        ({"field": "data.classes", "op": "contains_any", "value": ["dob", "income"]}, True),
        ({"field": "data.rows", "op": "gt", "value": 1000}, True),
        ({"field": "model.auc", "op": "lt", "value": 0.75}, False),
        ({"field": "model.auc", "op": "gte", "value": 0.81}, True),
        ({"field": "model.id", "op": "matches", "value": r"credit-risk-v\d+"}, True),
        ({"field": "model.id", "op": "exists"}, True),
        ({"field": "model.owner", "op": "exists", "value": False}, True),
    ],
)
def test_leaf_operators(raw, expected):
    assert holds(raw) is expected


def test_missing_field_never_matches_a_comparison():
    assert holds({"field": "model.owner", "op": "ne", "value": "risk-team"}) is False
    assert holds({"field": "model.owner", "op": "not_in", "value": ["x"]}) is False


def test_ordering_ignores_mismatched_types():
    assert holds({"field": "model.id", "op": "gt", "value": 3}) is False
    assert holds({"field": "data.rows", "op": "gt", "value": True}) is False


def test_combinators():
    ssn_external = {
        "all": [
            {"field": "data.classes", "op": "contains", "value": "ssn"},
            {"field": "destination.zone", "op": "eq", "value": "external"},
        ]
    }
    assert holds(ssn_external)
    assert holds({"any": [{"field": "step.kind", "op": "eq", "value": "train"}, ssn_external]})
    assert not holds({"not": ssn_external})


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("text", "must be a mapping"),
        ({"all": []}, "non-empty list"),
        ({"all": [{"field": "a", "op": "eq", "value": 1}], "any": []}, "only key"),
        ({"field": "a", "op": "approx", "value": 1}, "unknown op"),
        ({"field": "a", "op": "eq"}, "needs a 'value'"),
        ({"field": "a", "op": "in", "value": "x"}, "list value"),
        ({"field": "a", "op": "matches", "value": "("}, "invalid regular expression"),
        ({"field": "a", "op": "eq", "value": 1, "extra": 2}, "unknown keys"),
        ({"op": "eq", "value": 1}, "'field'"),
    ],
)
def test_malformed_conditions_are_rejected_with_a_path(raw, message):
    with pytest.raises(ConditionError, match=message):
        parse_condition(raw)
