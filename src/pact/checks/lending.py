"""Checks for lending pipelines."""

from collections.abc import Mapping
from typing import Any

from pact.policy.checks import CheckRegistry, CheckResult


def model_in_register(context: Mapping[str, Any], params: Mapping[str, Any]) -> CheckResult:
    """The scoring model must be listed in the approved model register."""
    model_id = (context.get("model") or {}).get("id")
    if not model_id:
        return CheckResult(False, "the step did not say which model it used")
    register = params.get("register") or {}
    if model_id not in register:
        return CheckResult(False, f"model {model_id} is not in the approved model register")
    return CheckResult(True)


def no_protected_features(context: Mapping[str, Any], params: Mapping[str, Any]) -> CheckResult:
    """No protected attribute appears among the model's input features."""
    features = (context.get("model") or {}).get("features")
    if features is None:
        return CheckResult(False, "the step did not list the model's input features")
    protected = {name.lower() for name in params.get("protected", [])}
    used = sorted(protected & {str(f).lower() for f in features})
    if used:
        return CheckResult(False, f"protected attributes used as features: {', '.join(used)}")
    return CheckResult(True)


def register(registry: CheckRegistry) -> None:
    registry.register("pact.model_in_register")(model_in_register)
    registry.register("pact.no_protected_features")(no_protected_features)
