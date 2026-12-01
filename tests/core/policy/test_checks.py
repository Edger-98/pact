import pytest

from pact.policy.checks import CheckRegistry, CheckResult


def test_register_and_run_normalizes_results():
    registry = CheckRegistry()

    @registry.register("amount_under_limit")
    def amount_under_limit(context, params):
        return context["amount"] <= params["limit"]

    @registry.register("model_is_approved")
    def model_is_approved(context, params):
        return CheckResult(False, "model is not in the register")

    assert "amount_under_limit" in registry
    assert registry.names() == ["amount_under_limit", "model_is_approved"]
    assert registry.run("amount_under_limit", {"amount": 10}, {"limit": 50}) == CheckResult(True)
    assert registry.run("model_is_approved", {}, {}).reason == "model is not in the register"


def test_duplicate_and_bad_names_are_rejected():
    registry = CheckRegistry()
    registry.register("dup")(lambda c, p: True)
    with pytest.raises(ValueError, match="already registered"):
        registry.register("dup")(lambda c, p: True)
    with pytest.raises(ValueError, match="invalid check name"):
        registry.register("has space")


def test_unexpected_return_type_is_an_error():
    registry = CheckRegistry()
    registry.register("bad")(lambda c, p: "yes")
    with pytest.raises(TypeError):
        registry.run("bad", {}, {})
