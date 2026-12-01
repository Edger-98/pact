"""Stored policy versions.

A policy version is immutable once saved: its YAML source and digest never
change, so a decision that names ``lending-baseline@2026.12.1`` can always be
traced to the exact rules that judged it. Rolling out a change means saving
a new version and activating it.
"""

from __future__ import annotations

from typing import Any

from django.db import models


class PolicyVersion(models.Model):
    policy_id = models.CharField(max_length=100)
    version = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    source = models.TextField()
    digest = models.CharField(max_length=71)
    is_active = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    activated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["policy_id", "-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["policy_id", "version"], name="unique_policy_version"),
            models.UniqueConstraint(
                fields=["policy_id"],
                condition=models.Q(is_active=True),
                name="one_active_version_per_policy",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.policy_id}@{self.version}{' (active)' if self.is_active else ''}"

    _IMMUTABLE = ("policy_id", "version", "source", "digest", "description")

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            stored = type(self).objects.filter(pk=self.pk).values(*self._IMMUTABLE).first()
            if stored and any(stored[name] != getattr(self, name) for name in self._IMMUTABLE):
                raise ValueError("Saved policy versions are immutable; save a new version instead.")
        super().save(*args, **kwargs)
