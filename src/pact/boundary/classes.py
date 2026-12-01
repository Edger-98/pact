"""Data classes PACT knows about and the groups policies can refer to.

A pipeline can declare the classes a step handles (``data.classes``) and the
scanner adds the ones it detects. Policies may name a single class (``ssn``)
or a group (``government_id``); ``expand`` turns a mix of both into classes.
"""

from __future__ import annotations

from collections.abc import Iterable

GROUPS: dict[str, frozenset[str]] = {
    "contact": frozenset({"email", "phone"}),
    "government_id": frozenset({"ssn"}),
    "financial_account": frozenset({"card_number", "routing_number", "account_number"}),
    "network_id": frozenset({"ip_address"}),
}

DETECTED_CLASSES: frozenset[str] = frozenset().union(*GROUPS.values())

GROUPS["personal"] = DETECTED_CLASSES


def expand(names: Iterable[str]) -> frozenset[str]:
    """Expand group names into classes; any other name is kept as a class."""
    classes: set[str] = set()
    for name in names:
        classes |= GROUPS.get(name, {name})
    return frozenset(classes)
