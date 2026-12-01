"""Detectors for personal and financial data in free text.

Each detector pairs a pattern with a validator, so a nine-digit order number
is not reported as a Social Security number and a random sixteen-digit string
is not reported as a card number unless it passes the Luhn check. Detectors
report where a match is and what class of data it is, never the value itself.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass


def luhn_valid(digits: str) -> bool:
    """The Luhn checksum used by payment card numbers."""
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char)
        if index % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


def aba_routing_valid(digits: str) -> bool:
    """The checksum on a nine-digit US bank routing (ABA) number."""
    if len(digits) != 9:
        return False
    weights = (3, 7, 1) * 3
    return sum(int(d) * w for d, w in zip(digits, weights, strict=True)) % 10 == 0


def ssn_valid(digits: str) -> bool:
    """Reject SSNs the Social Security Administration never issues."""
    area, group, serial = digits[:3], digits[3:5], digits[5:]
    if area in ("000", "666") or area.startswith("9"):
        return False
    return group != "00" and serial != "0000"


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


@dataclass(frozen=True)
class Detector:
    data_class: str
    pattern: re.Pattern[str]
    validate: Callable[[str], bool] | None = None

    def find(self, text: str) -> list[tuple[int, int]]:
        spans = []
        for match in self.pattern.finditer(text):
            if self.validate is None or self.validate(match.group(0)):
                spans.append(match.span())
        return spans


EMAIL = Detector(
    "email",
    re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"),
)

US_PHONE = Detector(
    "phone",
    re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?[2-9]\d{2}\)?[\s.-]?[2-9]\d{2}[\s.-]?\d{4}(?!\d)"),
)

SSN = Detector(
    "ssn",
    re.compile(r"(?<!\d)\d{3}[- ]?\d{2}[- ]?\d{4}(?!\d)"),
    lambda text: len(_digits(text)) == 9 and ssn_valid(_digits(text)),
)

CARD_NUMBER = Detector(
    "card_number",
    re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)"),
    lambda text: 13 <= len(_digits(text)) <= 19 and luhn_valid(_digits(text)),
)

ROUTING_NUMBER = Detector(
    "routing_number",
    re.compile(r"(?<!\d)\d{9}(?!\d)"),
    lambda text: aba_routing_valid(text),
)

IP_ADDRESS = Detector(
    "ip_address",
    re.compile(
        r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])"
    ),
)

# Order matters when matches overlap: earlier detectors win.
DEFAULT_DETECTORS: tuple[Detector, ...] = (
    EMAIL,
    CARD_NUMBER,
    SSN,
    ROUTING_NUMBER,
    US_PHONE,
    IP_ADDRESS,
)
