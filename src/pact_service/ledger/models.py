"""The append-only decision log.

Records are only ever inserted. The model refuses updates and deletes, and a
database trigger (see migration 0002) refuses them again for anyone who goes
around the ORM, so the hash chain is the last line of defence, not the only
one.
"""

from __future__ import annotations

from typing import Any

from django.db import models

from pact.ledger import ChainRecord, format_timestamp


class AppendOnlyError(Exception):
    """Raised when code tries to change or remove a logged decision."""


class DecisionQuerySet(models.QuerySet):
    def update(self, **kwargs: Any) -> int:
        raise AppendOnlyError("The decision log is append-only; records cannot be updated.")

    def delete(self) -> tuple[int, dict[str, int]]:
        raise AppendOnlyError("The decision log is append-only; records cannot be deleted.")


class DecisionRecord(models.Model):
    class Mode(models.TextChoices):
        GATE = "gate", "Gate"
        WATCH = "watch", "Watch"

    class Outcome(models.TextChoices):
        ALLOW = "allow", "Allow"
        DENY = "deny", "Deny"
        REQUIRE_REVIEW = "require_review", "Require review"
        RECORDED = "recorded", "Recorded"

    seq = models.BigIntegerField(unique=True, editable=False)
    recorded_at = models.DateTimeField(editable=False)
    pipeline = models.CharField(max_length=200)
    run_id = models.CharField(max_length=200, blank=True)
    step = models.CharField(max_length=200)
    mode = models.CharField(max_length=10, choices=Mode.choices)
    outcome = models.CharField(max_length=20, choices=Outcome.choices)
    reasons = models.JSONField(default=list, blank=True)
    evaluations = models.JSONField(default=list, blank=True)
    context = models.JSONField(default=dict, blank=True)
    policy_version = models.CharField(max_length=100, blank=True)
    # Git commit of the code that made the decision, or "unknown". Null only on
    # records written before PACT tracked commits; those were hashed without
    # this field, so the payload leaves it out for them. Null and "" must stay
    # distinct, hence null on a CharField.
    code_commit = models.CharField(  # noqa: DJ001
        max_length=64, null=True, blank=True, editable=False
    )
    prev_hash = models.CharField(max_length=64, editable=False)
    record_hash = models.CharField(max_length=64, unique=True, editable=False)

    objects = DecisionQuerySet.as_manager()

    class Meta:
        ordering = ["seq"]
        indexes = [
            models.Index(fields=["pipeline", "recorded_at"]),
            models.Index(fields=["outcome", "recorded_at"]),
            models.Index(fields=["run_id"]),
        ]

    def __str__(self) -> str:
        return f"#{self.seq} {self.pipeline}/{self.step}: {self.outcome}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise AppendOnlyError("The decision log is append-only; records cannot be updated.")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise AppendOnlyError("The decision log is append-only; records cannot be deleted.")

    def payload(self) -> dict[str, Any]:
        """The fields the hash covers, in the form they were hashed."""
        payload = {
            "seq": self.seq,
            "recorded_at": format_timestamp(self.recorded_at),
            "pipeline": self.pipeline,
            "run_id": self.run_id,
            "step": self.step,
            "mode": self.mode,
            "outcome": self.outcome,
            "reasons": self.reasons,
            "evaluations": self.evaluations,
            "context": self.context,
            "policy_version": self.policy_version,
        }
        if self.code_commit is not None:
            payload["code_commit"] = self.code_commit
        return payload

    def as_chain_record(self) -> ChainRecord:
        return ChainRecord(self.seq, self.prev_hash, self.record_hash, self.payload())
