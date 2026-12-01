"""PACT: auditable AI and data pipelines.

The ``pact`` package is the framework-free core: hash chaining, policy
evaluation, data boundary checks and evidence building. The Django service in
``pact_service`` exposes it over HTTP and stores the decision log.
"""

__version__ = "0.1.0.dev0"

__all__ = ["__version__"]
