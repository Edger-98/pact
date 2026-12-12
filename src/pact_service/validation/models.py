"""Model versions and the validation evidence behind them.

A model version must be registered before any run or decision can name it.
Validation runs are append-only, like the decision log: a wrong result is
fixed by recording a new run, never by changing an old one.
"""

from __future__ import annotations

from typing import Any

from django.db import models

from pact_service.policies.models import PolicyVersion


class AppendOnlyError(Exception):
    """Raised when code tries to change or remove a validation run."""


class ModelVersion(models.Model):
    name = models.CharField(max_length=200)
    version = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    registered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "-registered_at"]
        constraints = [
            models.UniqueConstraint(fields=["name", "version"], name="unique_model_version"),
        ]

    def __str__(self) -> str:
        return f"{self.name}@{self.version}"

    _IMMUTABLE = ("name", "version")

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            stored = type(self).objects.filter(pk=self.pk).values(*self._IMMUTABLE).first()
            if stored and any(stored[f] != getattr(self, f) for f in self._IMMUTABLE):
                raise ValueError("A registered model version's name and version can't change.")
        super().save(*args, **kwargs)


class GoldenSet(models.Model):
    """A versioned set of known inputs and expected outputs for one model.

    ``cases`` is a list of {"id", "input", "expected", "tolerance"}, where
    tolerance is {"kind": "equal"} or {"kind": "abs", "value": 0.01}.
    """

    model_name = models.CharField(max_length=200)
    version = models.CharField(max_length=100)
    cases = models.JSONField()
    digest = models.CharField(max_length=71)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["model_name", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["model_name", "version"], name="unique_golden_set_version"
            ),
        ]

    def __str__(self) -> str:
        return f"golden:{self.model_name}@{self.version}"

    _IMMUTABLE = ("model_name", "version", "cases", "digest")

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            stored = type(self).objects.filter(pk=self.pk).values(*self._IMMUTABLE).first()
            if stored and any(stored[f] != getattr(self, f) for f in self._IMMUTABLE):
                raise ValueError("Saved golden sets are immutable; save a new version instead.")
        super().save(*args, **kwargs)


class ValidationRunQuerySet(models.QuerySet):
    def update(self, **kwargs: Any) -> int:
        raise AppendOnlyError("Validation runs are append-only; they cannot be updated.")

    def delete(self) -> tuple[int, dict[str, int]]:
        raise AppendOnlyError("Validation runs are append-only; they cannot be deleted.")


class ValidationRun(models.Model):
    class Kind(models.TextChoices):
        GOLDEN = "golden", "Golden set"
        METRICS = "metrics", "Metrics"

    model_version = models.ForeignKey(
        ModelVersion, on_delete=models.PROTECT, related_name="validation_runs"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    # Exactly one of these is set, matching the kind.
    golden_set = models.ForeignKey(
        GoldenSet, on_delete=models.PROTECT, null=True, blank=True, related_name="runs"
    )
    policy_version = models.ForeignKey(
        PolicyVersion, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    passed = models.BooleanField()
    # Golden: per-case output and verdict. Metrics: submitted values and verdicts.
    details = models.JSONField(default=dict, blank=True)
    ran_at = models.DateTimeField(auto_now_add=True, editable=False)

    objects = ValidationRunQuerySet.as_manager()

    class Meta:
        ordering = ["-ran_at"]
        indexes = [models.Index(fields=["model_version", "kind", "ran_at"])]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(kind="golden", golden_set__isnull=False, policy_version__isnull=True)
                    | models.Q(
                        kind="metrics", golden_set__isnull=True, policy_version__isnull=False
                    )
                ),
                name="validation_run_source_matches_kind",
            ),
        ]

    def __str__(self) -> str:
        verdict = "pass" if self.passed else "fail"
        return f"{self.model_version} {self.kind}: {verdict}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise AppendOnlyError("Validation runs are append-only; they cannot be updated.")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise AppendOnlyError("Validation runs are append-only; they cannot be deleted.")
