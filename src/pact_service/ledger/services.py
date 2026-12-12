"""Writing to and checking the decision log."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC
from typing import Any

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from pact.build_info import UNKNOWN_COMMIT, normalize_commit
from pact.ledger import GENESIS_HASH, VerificationResult, canonical_json, compute_hash, verify_chain

from .models import DecisionRecord

# Arbitrary constant naming PACT's Postgres advisory lock for appends.
_APPEND_LOCK_KEY = 0x50414354  # "PACT"


def _roundtrip(value: Any) -> Any:
    """Return the value as it will read back from the database.

    Hashing the round-tripped form means a record verifies the same way
    before and after it is stored.
    """
    return json.loads(canonical_json({"v": value}))["v"]


def _lock_for_append() -> None:
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [_APPEND_LOCK_KEY])


def append_decision(
    *,
    pipeline: str,
    step: str,
    mode: str,
    outcome: str,
    run_id: str = "",
    reasons: list[str] | None = None,
    evaluations: list[dict[str, Any]] | None = None,
    context: dict[str, Any] | None = None,
    policy_version: str = "",
    code_commit: str | None = None,
) -> DecisionRecord:
    """Append one decision to the log and return the stored record.

    ``code_commit`` defaults to the commit stamped into the running build.
    Anything that is not a full commit id is stored as ``unknown``, so a
    decision is never lost for want of build information.

    Appends are serialized so two writers can never claim the same position in
    the chain.
    """
    if code_commit is None:
        code_commit = getattr(settings, "PACT_CODE_COMMIT", UNKNOWN_COMMIT)
    code_commit = normalize_commit(code_commit)
    with transaction.atomic():
        _lock_for_append()
        last = DecisionRecord.objects.order_by("-seq").only("seq", "record_hash").first()
        seq = last.seq + 1 if last else 1
        prev_hash = last.record_hash if last else GENESIS_HASH
        record = DecisionRecord(
            seq=seq,
            recorded_at=timezone.now().astimezone(UTC),
            pipeline=pipeline,
            run_id=run_id,
            step=step,
            mode=mode,
            outcome=outcome,
            reasons=_roundtrip(list(reasons or [])),
            evaluations=_roundtrip(list(evaluations or [])),
            context=_roundtrip(dict(context or {})),
            policy_version=policy_version,
            code_commit=code_commit,
            prev_hash=prev_hash,
        )
        record.full_clean(exclude=["record_hash"])
        record.record_hash = compute_hash(prev_hash, record.payload())
        record.save(force_insert=True)
    return record


def _iter_chain(batch_size: int = 1000) -> Iterator:
    for record in DecisionRecord.objects.order_by("seq").iterator(chunk_size=batch_size):
        yield record.as_chain_record()


def verify_log() -> VerificationResult:
    """Re-walk the whole stored log and check every hash and link."""
    return verify_chain(_iter_chain())
