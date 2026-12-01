"""The data boundary check: which data classes may go to which destinations.

A YAML rule calls it with an allow-list per destination::

    - id: data-boundary
      check: pact.data_boundary
      params:
        destinations:
          internal: [personal, income]
          partner: [contact]
          external: []
      effect: deny

Classes come from ``data.classes`` (declared by the pipeline, plus whatever
the PACT service detected in the step's context) and the destination from
``destination.zone``; both paths can be changed with ``classes_field`` and
``destination_field``. Classes and allow-lists may use group names such as
``government_id``. The check fails closed: a step that does not say where
its data goes, or goes somewhere not listed, may carry no classified data.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pact.boundary import expand
from pact.policy.checks import CheckRegistry, CheckResult
from pact.policy.conditions import MISSING, resolve


def data_boundary(context: Mapping[str, Any], params: Mapping[str, Any]) -> CheckResult:
    classes_value = resolve(context, params.get("classes_field", "data.classes"))
    if classes_value is MISSING or classes_value is None:
        classes_value = []
    if not isinstance(classes_value, list):
        return CheckResult(False, "data classes must be a list")
    classes = expand(str(name) for name in classes_value)
    if not classes:
        return CheckResult(True)

    destination_field = params.get("destination_field", "destination.zone")
    destination = resolve(context, destination_field)
    if destination is MISSING or destination in (None, ""):
        return CheckResult(
            False,
            f"the step carries {', '.join(sorted(classes))} but did not set {destination_field}",
        )

    destinations = params.get("destinations") or {}
    allowed = expand(destinations.get(str(destination)) or [])
    blocked = sorted(classes - allowed)
    if blocked:
        return CheckResult(False, f"{', '.join(blocked)} may not go to {destination}")
    return CheckResult(True)


def register(registry: CheckRegistry) -> None:
    registry.register("pact.data_boundary")(data_boundary)
