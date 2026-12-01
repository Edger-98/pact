"""Policies and rules, and loading them from YAML.

A policy file looks like this::

    policy: lending-baseline
    version: "2026.12.1"
    description: Baseline controls for consumer lending pipelines.
    default: allow            # outcome when no rule objects (allow or deny)
    rules:
      - id: no-ssn-to-external
        description: SSNs never leave the bank.
        when:
          all:
            - {field: data.classes, op: contains, value: ssn}
            - {field: destination.zone, op: eq, value: external}
        effect: deny
        reason: SSNs may not be sent outside the bank.

      - id: credit-model-approved
        when: {field: step.kind, op: eq, value: inference}
        check: model_is_approved
        params: {approved_models: [credit-risk-v7]}
        effect: deny

A rule with only ``when`` applies its effect when the condition holds. A rule
with a ``check`` applies its effect when the check fails, and ``when`` then
only scopes which steps the check runs on. Effects are ``deny``,
``require_review`` and ``allow``; ``allow`` only matters under ``default:
deny``, and a deny from any rule still wins.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

import yaml

from pact.ledger import canonical_json

from .checks import CheckRegistry
from .conditions import Condition, ConditionError, parse_condition

EFFECTS = ("deny", "require_review", "allow")
DEFAULTS = ("allow", "deny")
_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{0,99}$")


class PolicyError(ValueError):
    """Raised when a policy document is invalid."""


@dataclass(frozen=True)
class Rule:
    id: str
    effect: str
    description: str = ""
    reason: str = ""
    when: Condition | None = None
    check: str | None = None
    params: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Policy:
    id: str
    version: str
    rules: tuple[Rule, ...]
    default: str = "allow"
    description: str = ""
    digest: str = ""

    def check_names(self) -> set[str]:
        return {rule.check for rule in self.rules if rule.check}


def _require_str(raw: Mapping[str, Any], key: str, path: str, *, required: bool = True) -> str:
    value = raw.get(key)
    if value is None and not required:
        return ""
    if not isinstance(value, str) or not value.strip():
        raise PolicyError(f"{path}.{key}: must be a non-empty string")
    return value.strip()


def _parse_rule(raw: Any, path: str) -> Rule:
    if not isinstance(raw, Mapping):
        raise PolicyError(f"{path}: a rule must be a mapping")
    unknown = set(raw) - {"id", "description", "reason", "when", "check", "params", "effect"}
    if unknown:
        raise PolicyError(f"{path}: unknown keys {sorted(unknown)}")
    rule_id = _require_str(raw, "id", path)
    if not _ID_PATTERN.match(rule_id):
        raise PolicyError(f"{path}.id: use lowercase letters, digits, '.', '_' or '-'")
    effect = raw.get("effect")
    if effect not in EFFECTS:
        raise PolicyError(f"{path}.effect: must be one of {list(EFFECTS)}")
    if "when" not in raw and "check" not in raw:
        raise PolicyError(f"{path}: a rule needs 'when', 'check' or both")
    try:
        when = parse_condition(raw["when"], f"{path}.when") if "when" in raw else None
    except ConditionError as exc:
        raise PolicyError(str(exc)) from exc
    check = _require_str(raw, "check", path) if "check" in raw else None
    params = raw.get("params", {})
    if not isinstance(params, Mapping):
        raise PolicyError(f"{path}.params: must be a mapping")
    if params and not check:
        raise PolicyError(f"{path}.params: only rules with a 'check' take params")
    if check and effect == "allow":
        raise PolicyError(f"{path}: a check cannot allow a step; use deny or require_review")
    return Rule(
        id=rule_id,
        effect=effect,
        description=_require_str(raw, "description", path, required=False),
        reason=_require_str(raw, "reason", path, required=False),
        when=when,
        check=check,
        params=dict(params),
    )


def policy_from_dict(raw: Any, *, registry: CheckRegistry | None = None) -> Policy:
    """Validate a parsed policy document.

    With a registry, every check a rule names must be registered, so a typo
    fails when the policy loads rather than when a pipeline runs.
    """
    if not isinstance(raw, Mapping):
        raise PolicyError("policy: the document must be a mapping")
    unknown = set(raw) - {"policy", "version", "description", "default", "rules"}
    if unknown:
        raise PolicyError(f"policy: unknown keys {sorted(unknown)}")
    policy_id = _require_str(raw, "policy", "policy")
    if not _ID_PATTERN.match(policy_id):
        raise PolicyError("policy.policy: use lowercase letters, digits, '.', '_' or '-'")
    version = raw.get("version")
    if isinstance(version, int | float):
        raise PolicyError("policy.version: quote the version so YAML keeps it as text")
    version = _require_str(raw, "version", "policy")
    default = raw.get("default", "allow")
    if default not in DEFAULTS:
        raise PolicyError(f"policy.default: must be one of {list(DEFAULTS)}")
    raw_rules = raw.get("rules")
    if not isinstance(raw_rules, list) or not raw_rules:
        raise PolicyError("policy.rules: must be a non-empty list")
    rules = tuple(_parse_rule(item, f"rules[{i}]") for i, item in enumerate(raw_rules))
    seen: set[str] = set()
    for rule in rules:
        if rule.id in seen:
            raise PolicyError(f"rules: duplicate rule id {rule.id!r}")
        seen.add(rule.id)
    policy = Policy(
        id=policy_id,
        version=version,
        rules=rules,
        default=default,
        description=_require_str(raw, "description", "policy", required=False),
        digest="sha256:" + hashlib.sha256(canonical_json(raw)).hexdigest(),
    )
    if registry is not None:
        missing = sorted(name for name in policy.check_names() if name not in registry)
        if missing:
            raise PolicyError(f"policy {policy_id}: unknown checks {missing}")
    return policy


def load_policy(text: str, *, registry: CheckRegistry | None = None) -> Policy:
    """Parse and validate a YAML policy document."""
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise PolicyError(f"policy: invalid YAML: {exc}") from exc
    return policy_from_dict(raw, registry=registry)
