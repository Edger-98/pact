"""Hash chain primitives for PACT's append-only decision log.

Every record is hashed together with the hash of the record before it:

    record_hash = SHA-256(prev_hash || canonical_json(payload))

Changing, removing or reordering any earlier record changes every hash after
it, so ``verify_chain`` can point at the first record that no longer fits.
This module has no storage of its own; the service persists records and calls
these functions, and a pipeline or auditor can run them on an exported log.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

GENESIS_HASH = "0" * 64
HASH_ALGORITHM = "sha256"


class CanonicalizationError(ValueError):
    """Raised when a payload holds a value that has no stable JSON form."""


def _normalize(value: Any, path: str = "$") -> Any:
    if value is None or isinstance(value, bool | str):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise CanonicalizationError(f"{path}: NaN and infinity are not allowed")
        return value
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise CanonicalizationError(f"{path}: NaN and infinity are not allowed")
        return str(value)
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise CanonicalizationError(f"{path}: datetimes must be timezone-aware")
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Mapping):
        out = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise CanonicalizationError(f"{path}: object keys must be strings")
            out[key] = _normalize(item, f"{path}.{key}")
        return out
    if isinstance(value, list | tuple):
        return [_normalize(item, f"{path}[{i}]") for i, item in enumerate(value)]
    raise CanonicalizationError(f"{path}: unsupported type {type(value).__name__}")


def canonical_json(payload: Mapping[str, Any]) -> bytes:
    """Serialize a payload to bytes that are identical for equal payloads.

    Keys are sorted, whitespace is removed and text is UTF-8, so the same
    logical record always hashes the same way regardless of key order.
    """
    normalized = _normalize(payload)
    return json.dumps(
        normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def format_timestamp(value: datetime) -> str:
    """Render a timestamp the one way the chain hashes it: UTC, microseconds, Z.

    Using a single fixed format keeps hashes identical whether a record is read
    from the database, the API or an export file.
    """
    if value.tzinfo is None:
        raise CanonicalizationError("timestamps must be timezone-aware")
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _check_hash(value: str, name: str) -> None:
    if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError(f"{name} must be 64 lowercase hex characters")


def compute_hash(prev_hash: str, payload: Mapping[str, Any]) -> str:
    """Return the hex SHA-256 that links ``payload`` to ``prev_hash``."""
    _check_hash(prev_hash, "prev_hash")
    digest = hashlib.sha256()
    digest.update(prev_hash.encode("ascii"))
    digest.update(canonical_json(payload))
    return digest.hexdigest()


@dataclass(frozen=True)
class ChainRecord:
    """The parts of a stored record that the chain covers."""

    seq: int
    prev_hash: str
    record_hash: str
    payload: Mapping[str, Any]


@dataclass(frozen=True)
class VerificationResult:
    ok: bool
    checked: int
    head_hash: str
    first_bad_seq: int | None = None
    reason: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "checked": self.checked,
            "head_hash": self.head_hash,
            "first_bad_seq": self.first_bad_seq,
            "reason": self.reason,
        }


def verify_chain(
    records: Iterable[ChainRecord],
    *,
    start_hash: str = GENESIS_HASH,
    start_seq: int = 1,
) -> VerificationResult:
    """Walk records in order and confirm every link and every hash.

    ``start_hash`` and ``start_seq`` let a caller verify a slice of a longer log
    when it already trusts the record just before the slice.
    """
    expected_prev = start_hash
    expected_seq = start_seq
    checked = 0
    for record in records:
        if record.seq != expected_seq:
            return VerificationResult(
                False,
                checked,
                expected_prev,
                record.seq,
                f"expected seq {expected_seq}, found {record.seq} (record missing or reordered)",
            )
        if record.prev_hash != expected_prev:
            return VerificationResult(
                False,
                checked,
                expected_prev,
                record.seq,
                "prev_hash does not match the previous record",
            )
        actual = compute_hash(record.prev_hash, record.payload)
        if actual != record.record_hash:
            return VerificationResult(
                False,
                checked,
                expected_prev,
                record.seq,
                "record_hash does not match the record's contents",
            )
        expected_prev = record.record_hash
        expected_seq += 1
        checked += 1
    return VerificationResult(True, checked, expected_prev)


_PAYLOAD_FIELDS = (
    "seq",
    "recorded_at",
    "pipeline",
    "run_id",
    "step",
    "mode",
    "outcome",
    "reasons",
    "evaluations",
    "context",
    "policy_version",
)


# Hashed only when present: records logged before PACT tracked the code commit
# were hashed without it and export it as null.
_OPTIONAL_PAYLOAD_FIELDS = ("code_commit",)


def chain_record_from_export(row: Mapping[str, Any]) -> ChainRecord:
    """Build a ChainRecord from one line of ``pact_export_log`` output."""
    payload = {name: row[name] for name in _PAYLOAD_FIELDS}
    for name in _OPTIONAL_PAYLOAD_FIELDS:
        if row.get(name) is not None:
            payload[name] = row[name]
    return ChainRecord(int(row["seq"]), row["prev_hash"], row["record_hash"], payload)
