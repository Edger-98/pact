"""API keys for pipelines, auditors and administrators.

A key looks like ``pact_<prefix>_<secret>``. Only the prefix and a SHA-256 of
the whole key are stored, so a database leak does not leak usable keys. Each
key carries scopes that limit what it can do:

* ``gate`` and ``watch``: submit steps (what a pipeline needs);
* ``read``: read and verify the decision log (what an auditor needs);
* ``admin``: manage policies.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

from django.db import models

SCOPES = ("gate", "watch", "read", "admin")
KEY_PREFIX = "pact_"


def hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


class ApiKey(models.Model):
    name = models.CharField(max_length=100, unique=True)
    prefix = models.CharField(max_length=12, unique=True, editable=False)
    key_hash = models.CharField(max_length=64, editable=False)
    scopes = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.prefix}, {','.join(self.scopes)})"

    @classmethod
    def issue(cls, name: str, scopes: list[str]) -> tuple[ApiKey, str]:
        """Create a key and return it with the raw secret, which is shown once."""
        unknown = sorted(set(scopes) - set(SCOPES))
        if unknown or not scopes:
            raise ValueError(f"scopes must be a non-empty subset of {list(SCOPES)}; got {scopes}")
        prefix = secrets.token_hex(4)
        raw_key = f"{KEY_PREFIX}{prefix}_{secrets.token_urlsafe(32)}"
        key = cls.objects.create(
            name=name, prefix=prefix, key_hash=hash_key(raw_key), scopes=sorted(set(scopes))
        )
        return key, raw_key

    def matches(self, raw_key: str) -> bool:
        return hmac.compare_digest(self.key_hash, hash_key(raw_key))

    def has_scope(self, scope: str) -> bool:
        return self.is_active and scope in self.scopes
