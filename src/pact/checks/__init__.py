"""Built-in Python checks that ship with PACT.

``default_registry()`` returns a registry holding them; a deployment can add
its own checks to the same registry.
"""

from pact.policy.checks import CheckRegistry

from . import boundary, lending


def default_registry() -> CheckRegistry:
    registry = CheckRegistry()
    lending.register(registry)
    boundary.register(registry)
    return registry


__all__ = ["default_registry"]
