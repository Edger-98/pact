"""Scan structured data for personal data, and redact it.

``scan_and_redact`` walks a JSON-like value (dicts, lists, strings, numbers)
and returns a redacted copy plus a list of findings. A value is flagged in
two ways:

* its text matches a detector (an SSN inside a free-text note), or
* it sits under a field whose name says what it is (``account_number``),
  which catches values that have no recognizable shape.

Findings carry the data class and where it was found, never the value, so
they are safe to log. Redaction replaces each match with ``[REDACTED:<class>]``.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from .detectors import DEFAULT_DETECTORS, Detector

MAX_DEPTH = 32

FIELD_HINTS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern, re.IGNORECASE), data_class)
    for pattern, data_class in (
        (r"^(ssn|social_?security(_?number)?|tax_?id|tin)$", "ssn"),
        (r"^(card_?number|pan|credit_?card(_?number)?)$", "card_number"),
        (r"^(routing_?number|aba(_?number)?|routing)$", "routing_number"),
        (r"^(account_?number|acct(_?(no|num|number))?|iban)$", "account_number"),
        (r"^(e_?mail(_?address)?)$", "email"),
        (r"^(phone(_?number)?|mobile|telephone)$", "phone"),
    )
)


_PLACEHOLDER = re.compile(r"^\[REDACTED:[a-z_]+\]$")


class ScanError(ValueError):
    """The value could not be scanned (for example, it is nested too deeply)."""


@dataclass(frozen=True)
class Finding:
    data_class: str
    path: str
    how: str  # "pattern" or "field_name"

    def as_dict(self) -> dict[str, str]:
        return {"data_class": self.data_class, "path": self.path, "how": self.how}


def placeholder(data_class: str) -> str:
    return f"[REDACTED:{data_class}]"


def field_hint(key: str) -> str | None:
    for pattern, data_class in FIELD_HINTS:
        if pattern.match(key):
            return data_class
    return None


def find_in_text(
    text: str, detectors: Sequence[Detector] = DEFAULT_DETECTORS
) -> list[tuple[str, int, int]]:
    """Non-overlapping matches as (data_class, start, end), in text order.

    When two detectors match overlapping text, the one listed first wins.
    """
    accepted: list[tuple[str, int, int]] = []
    for detector in detectors:
        for start, end in detector.find(text):
            if all(end <= s or start >= e for _, s, e in accepted):
                accepted.append((detector.data_class, start, end))
    return sorted(accepted, key=lambda match: match[1])


def redact_text(text: str, detectors: Sequence[Detector] = DEFAULT_DETECTORS) -> str:
    redacted, _ = _redact_string(text, "", detectors)
    return redacted


def _redact_string(
    text: str, path: str, detectors: Sequence[Detector]
) -> tuple[str, list[Finding]]:
    matches = find_in_text(text, detectors)
    if not matches:
        return text, []
    parts, cursor = [], 0
    for data_class, start, end in matches:
        parts.append(text[cursor:start])
        parts.append(placeholder(data_class))
        cursor = end
    parts.append(text[cursor:])
    findings = [Finding(data_class, path, "pattern") for data_class, _, _ in matches]
    return "".join(parts), findings


def _join(path: str, key: str) -> str:
    return f"{path}.{key}" if path else key


def _walk(
    value: Any, path: str, depth: int, detectors: Sequence[Detector], findings: list[Finding]
) -> Any:
    if depth > MAX_DEPTH:
        raise ScanError(f"data is nested more than {MAX_DEPTH} levels deep at {path or 'top'}")
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            child = _join(path, str(key))
            hinted = field_hint(str(key))
            if hinted and isinstance(item, (str, int)) and not isinstance(item, bool):
                # An empty value or one PACT already redacted has nothing to hide.
                if str(item).strip() and not _PLACEHOLDER.match(str(item)):
                    findings.append(Finding(hinted, child, "field_name"))
                    out[key] = placeholder(hinted)
                    continue
            out[key] = _walk(item, child, depth + 1, detectors, findings)
        return out
    if isinstance(value, (list, tuple)):
        return [
            _walk(item, f"{path}[{index}]", depth + 1, detectors, findings)
            for index, item in enumerate(value)
        ]
    if isinstance(value, str):
        redacted, found = _redact_string(value, path, detectors)
        findings.extend(found)
        return redacted
    if isinstance(value, int) and not isinstance(value, bool) and abs(value) >= 10**8:
        # Long integers can be SSNs, routing or card numbers sent as numbers.
        redacted, found = _redact_string(str(value), path, detectors)
        if found:
            findings.extend(found)
            return redacted
    return value


def scan_and_redact(
    value: Any, detectors: Sequence[Detector] = DEFAULT_DETECTORS
) -> tuple[Any, list[Finding]]:
    """Return a redacted copy of ``value`` and what was found in it."""
    findings: list[Finding] = []
    redacted = _walk(value, "", 0, detectors, findings)
    return redacted, findings


def scan(value: Any, detectors: Sequence[Detector] = DEFAULT_DETECTORS) -> list[Finding]:
    return scan_and_redact(value, detectors)[1]


def classes_found(findings: Sequence[Finding]) -> list[str]:
    return sorted({finding.data_class for finding in findings})
