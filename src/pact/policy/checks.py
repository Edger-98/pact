"""Named Python checks that YAML rules can call.

Some controls are easier to express in code than in YAML, such as looking up a
model in an approval register or checking a fairness metric. A check is a
plain function registered under a name::

    registry = CheckRegistry()

    @registry.register("model_is_approved")
    def model_is_approved(context, params):
        approved = params["approved_models"]
        model_id = context.get("model", {}).get("id")
        return CheckResult(model_id in approved, f"model {model_id} is not approved")

A YAML rule refers to the check by name. The check only reports pass or fail;
the rule decides what a failure means (deny or require review), and the
result is combined with every other rule, so a check can never allow a step
on its own.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CheckResult:
    passed: bool
    reason: str = ""


CheckFn = Callable[[Mapping[str, Any], Mapping[str, Any]], "CheckResult | bool"]


class CheckRegistry:
    """A set of named checks. Pass one to the engine; there is no global state."""

    def __init__(self) -> None:
        self._checks: dict[str, CheckFn] = {}

    def register(self, name: str) -> Callable[[CheckFn], CheckFn]:
        if not name or not name.replace("_", "").replace(".", "").isalnum():
            raise ValueError(f"invalid check name {name!r}: use letters, digits, '_' and '.'")

        def decorator(fn: CheckFn) -> CheckFn:
            if name in self._checks:
                raise ValueError(f"check {name!r} is already registered")
            self._checks[name] = fn
            return fn

        return decorator

    def __contains__(self, name: object) -> bool:
        return name in self._checks

    def names(self) -> list[str]:
        return sorted(self._checks)

    def run(self, name: str, context: Mapping[str, Any], params: Mapping[str, Any]) -> CheckResult:
        """Run a check and normalize what it returns.

        Raises KeyError for an unknown check; the engine turns any exception
        into a failed check, so an error can never let a step through.
        """
        result = self._checks[name](context, params)
        if isinstance(result, CheckResult):
            return result
        if isinstance(result, bool):
            return CheckResult(result)
        raise TypeError(f"check {name!r} returned {type(result).__name__}, not CheckResult or bool")
