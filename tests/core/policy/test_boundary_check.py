import pytest

from pact.checks import default_registry
from pact.checks.boundary import data_boundary

PARAMS = {"destinations": {"internal": ["personal", "income"], "partner": ["contact"]}}


def ctx(classes, zone=None):
    context = {"data": {"classes": classes}}
    if zone is not None:
        context["destination"] = {"zone": zone}
    return context


@pytest.mark.parametrize(
    ("context", "passed", "reason"),
    [
        (ctx(["ssn", "income"], "internal"), True, ""),
        (ctx(["email"], "partner"), True, ""),
        (ctx(["email", "ssn"], "partner"), False, "ssn may not go to partner"),
        (ctx(["government_id"], "partner"), False, "ssn may not go to partner"),
        (ctx(["email"], "external"), False, "email may not go to external"),
        (ctx(["email"]), False, "the step carries email but did not set destination.zone"),
        (ctx([]), True, ""),
        ({}, True, ""),
        (ctx("ssn", "internal"), False, "data classes must be a list"),
    ],
)
def test_data_boundary(context, passed, reason):
    result = data_boundary(context, PARAMS)
    assert (result.passed, result.reason) == (passed, reason)


def test_custom_fields():
    params = {**PARAMS, "classes_field": "payload.kinds", "destination_field": "target"}
    assert data_boundary({"payload": {"kinds": ["ssn"]}, "target": "internal"}, params).passed


def test_registered_by_default():
    assert "pact.data_boundary" in default_registry()
