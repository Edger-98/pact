import textwrap

import pytest

from pact.policy.checks import CheckRegistry
from pact.policy.model import PolicyError, load_policy

GOOD = textwrap.dedent(
    """
    policy: lending-baseline
    version: "2026.12.1"
    description: Baseline controls for consumer lending.
    rules:
      - id: no-ssn-to-external
        when:
          all:
            - {field: data.classes, op: contains, value: ssn}
            - {field: destination.zone, op: eq, value: external}
        effect: deny
        reason: SSNs may not leave the bank.
      - id: credit-model-approved
        when: {field: step.kind, op: eq, value: inference}
        check: model_is_approved
        params: {approved_models: [credit-risk-v7]}
        effect: deny
    """
)


def test_loads_a_valid_policy():
    policy = load_policy(GOOD)
    assert policy.id == "lending-baseline"
    assert policy.version == "2026.12.1"
    assert policy.default == "allow"
    assert [rule.id for rule in policy.rules] == ["no-ssn-to-external", "credit-model-approved"]
    assert policy.rules[1].params == {"approved_models": ["credit-risk-v7"]}
    assert policy.check_names() == {"model_is_approved"}
    assert policy.digest.startswith("sha256:")


def test_digest_ignores_formatting_but_not_content():
    reformatted = GOOD.replace("description: Baseline", "description:   Baseline")
    assert load_policy(reformatted).digest == load_policy(GOOD).digest
    changed = GOOD.replace("SSNs may not", "SSNs should not")
    assert load_policy(changed).digest != load_policy(GOOD).digest


def test_registry_catches_unknown_checks_at_load_time():
    registry = CheckRegistry()
    with pytest.raises(PolicyError, match="unknown checks"):
        load_policy(GOOD, registry=registry)
    registry.register("model_is_approved")(lambda c, p: True)
    load_policy(GOOD, registry=registry)


def rules_policy(rules_yaml, header='policy: p\nversion: "1"\n'):
    return header + "rules:\n" + textwrap.indent(textwrap.dedent(rules_yaml), "  ")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("- not a mapping", "must be a mapping"),
        (
            "policy: p\nversion: 1\nrules: [{id: a, effect: deny, when: {field: x, op: exists}}]",
            "quote the version",
        ),
        ('policy: p\nversion: "1"\nrules: []', "non-empty list"),
        (
            'policy: p\nversion: "1"\ndefault: maybe\nrules: [{id: a, effect: deny, check: c}]',
            "policy.default",
        ),
        ('policy: Bad Name\nversion: "1"\nrules: [{id: a, effect: deny, check: c}]', "lowercase"),
        (rules_policy("- {id: a, effect: block, check: c}"), "effect"),
        (rules_policy("- {id: a, effect: deny}"), "needs 'when', 'check' or both"),
        (rules_policy("- {id: a, effect: allow, check: c}"), "cannot allow"),
        (
            rules_policy("- {id: a, effect: deny, when: {field: x, op: exists}, params: {k: 1}}"),
            "only rules with a 'check'",
        ),
        (
            rules_policy("- {id: a, effect: deny, when: {field: x, op: nope, value: 1}}"),
            r"rules\[0\]\.when: unknown op",
        ),
        (
            rules_policy("- {id: a, effect: deny, check: c}\n- {id: a, effect: deny, check: d}"),
            "duplicate rule id",
        ),
        (rules_policy("- {id: a, effect: deny, check: c, typo: 1}"), "unknown keys"),
        ("policy: [unclosed", "invalid YAML"),
    ],
)
def test_invalid_policies_fail_with_a_clear_message(text, message):
    with pytest.raises(PolicyError, match=message):
        load_policy(text)
