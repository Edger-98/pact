"""The condition language used in YAML rules.

A condition is either a leaf that compares one field of the step context::

    {field: data.classes, op: contains, value: ssn}

or a combinator over other conditions::

    {all: [...]}   every child holds
    {any: [...]}   at least one child holds
    {not: {...}}   the child does not hold

Fields are dotted paths into the context a pipeline sends with each step. A
missing field never satisfies a comparison, so a rule cannot match by
accident on data the pipeline did not send; use ``exists`` to require it.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

MISSING = object()


class ConditionError(ValueError):
    """Raised when a condition is malformed."""


def resolve(context: Mapping[str, Any], path: str) -> Any:
    """Return the value at a dotted path, or MISSING."""
    current: Any = context
    for part in path.split("."):
        if isinstance(current, Mapping) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        else:
            return MISSING
    return current


def _contains(actual: Any, expected: Any) -> bool:
    if isinstance(actual, str):
        return isinstance(expected, str) and expected in actual
    if isinstance(actual, list | tuple | set | frozenset):
        return expected in actual
    if isinstance(actual, Mapping):
        return expected in actual
    return False


def _ordered(compare: Callable[[Any, Any], bool]) -> Callable[[Any, Any], bool]:
    def op(actual: Any, expected: Any) -> bool:
        numeric = (int, float)
        if isinstance(actual, bool) or isinstance(expected, bool):
            return False
        if isinstance(actual, numeric) and isinstance(expected, numeric):
            return compare(actual, expected)
        if isinstance(actual, str) and isinstance(expected, str):
            return compare(actual, expected)
        return False

    return op


OPERATORS: dict[str, Callable[[Any, Any], bool]] = {
    "eq": lambda a, e: a == e,
    "ne": lambda a, e: a != e,
    "in": lambda a, e: a in e,
    "not_in": lambda a, e: a not in e,
    "contains": _contains,
    "not_contains": lambda a, e: not _contains(a, e),
    "contains_any": lambda a, e: any(_contains(a, item) for item in e),
    "gt": _ordered(lambda a, e: a > e),
    "gte": _ordered(lambda a, e: a >= e),
    "lt": _ordered(lambda a, e: a < e),
    "lte": _ordered(lambda a, e: a <= e),
    "matches": lambda a, e: isinstance(a, str) and re.fullmatch(e, a) is not None,
}

LIST_VALUE_OPERATORS = {"in", "not_in", "contains_any"}


@dataclass(frozen=True)
class Condition:
    """A validated condition tree."""

    kind: str  # "leaf", "all", "any", "not"
    field: str | None = None
    op: str | None = None
    value: Any = None
    children: tuple[Condition, ...] = ()

    def evaluate(self, context: Mapping[str, Any]) -> bool:
        if self.kind == "all":
            return all(child.evaluate(context) for child in self.children)
        if self.kind == "any":
            return any(child.evaluate(context) for child in self.children)
        if self.kind == "not":
            return not self.children[0].evaluate(context)
        actual = resolve(context, self.field or "")
        if self.op == "exists":
            return (actual is not MISSING) == bool(self.value)
        if actual is MISSING:
            return False
        return OPERATORS[self.op](actual, self.value)


def parse_condition(raw: Any, path: str = "when") -> Condition:
    """Validate a condition from YAML and build its tree."""
    if not isinstance(raw, Mapping):
        raise ConditionError(f"{path}: a condition must be a mapping")
    combinators = [key for key in ("all", "any", "not") if key in raw]
    if combinators:
        if len(raw) != 1:
            raise ConditionError(f"{path}: '{combinators[0]}' must be the only key")
        key = combinators[0]
        if key == "not":
            return Condition("not", children=(parse_condition(raw["not"], f"{path}.not"),))
        items = raw[key]
        if not isinstance(items, list) or not items:
            raise ConditionError(f"{path}.{key}: must be a non-empty list")
        children = tuple(
            parse_condition(item, f"{path}.{key}[{i}]") for i, item in enumerate(items)
        )
        return Condition(key, children=children)

    unknown = set(raw) - {"field", "op", "value"}
    if unknown:
        raise ConditionError(f"{path}: unknown keys {sorted(unknown)}")
    field, op = raw.get("field"), raw.get("op")
    if not isinstance(field, str) or not field:
        raise ConditionError(f"{path}: 'field' must be a non-empty string")
    if op == "exists":
        value = raw.get("value", True)
        if not isinstance(value, bool):
            raise ConditionError(f"{path}: 'exists' takes true or false")
        return Condition("leaf", field=field, op=op, value=value)
    if op not in OPERATORS:
        raise ConditionError(
            f"{path}: unknown op {op!r}; use one of {sorted([*OPERATORS, 'exists'])}"
        )
    if "value" not in raw:
        raise ConditionError(f"{path}: op {op!r} needs a 'value'")
    value = raw["value"]
    if op in LIST_VALUE_OPERATORS:
        if not isinstance(value, list):
            raise ConditionError(f"{path}: op {op!r} needs a list value")
        value = tuple(value)
    if op == "matches":
        if not isinstance(value, str):
            raise ConditionError(f"{path}: 'matches' needs a regular expression string")
        try:
            re.compile(value)
        except re.error as exc:
            raise ConditionError(f"{path}: invalid regular expression: {exc}") from exc
    return Condition("leaf", field=field, op=op, value=value)
