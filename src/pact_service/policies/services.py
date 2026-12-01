"""Saving, activating and loading policies."""

from __future__ import annotations

from functools import lru_cache

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.module_loading import import_string

from pact.policy import CheckRegistry, Policy, load_policy

from .models import PolicyVersion


@lru_cache(maxsize=1)
def check_registry() -> CheckRegistry:
    """The registry of Python checks, built once from PACT_CHECK_REGISTRY."""
    factory = import_string(settings.PACT_CHECK_REGISTRY)
    return factory()


@lru_cache(maxsize=256)
def _parse(source: str, digest: str) -> Policy:
    policy = load_policy(source, registry=check_registry())
    if policy.digest != digest:
        raise ValueError(f"stored digest {digest} does not match policy source")
    return policy


def save_policy(source: str, *, activate: bool = False) -> PolicyVersion:
    """Validate YAML and store it as a new, immutable version.

    Raises pact.policy.PolicyError if the document is invalid or names a check
    that is not registered.
    """
    policy = load_policy(source, registry=check_registry())
    with transaction.atomic():
        version = PolicyVersion.objects.create(
            policy_id=policy.id,
            version=policy.version,
            description=policy.description,
            source=source,
            digest=policy.digest,
        )
        if activate:
            activate_version(version)
    return version


def activate_version(version: PolicyVersion) -> PolicyVersion:
    """Make this version the active one for its policy."""
    with transaction.atomic():
        current = PolicyVersion.objects.select_for_update().filter(
            policy_id=version.policy_id, is_active=True
        )
        for other in current:
            if other.pk != version.pk:
                other.is_active = False
                other.save(update_fields=["is_active"])
        version.is_active = True
        version.activated_at = timezone.now()
        version.save(update_fields=["is_active", "activated_at"])
    return version


def deactivate_policy(policy_id: str) -> int:
    count = 0
    for version in PolicyVersion.objects.filter(policy_id=policy_id, is_active=True):
        version.is_active = False
        version.save(update_fields=["is_active"])
        count += 1
    return count


def active_policies() -> list[Policy]:
    """Parsed active policies, ordered by policy id for stable decisions."""
    rows = PolicyVersion.objects.filter(is_active=True).order_by("policy_id")
    return [_parse(row.source, row.digest) for row in rows]
