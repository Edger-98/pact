from datetime import UTC, datetime
from decimal import Decimal

import pytest

from pact.ledger import (
    GENESIS_HASH,
    CanonicalizationError,
    ChainRecord,
    canonical_json,
    compute_hash,
    verify_chain,
)


def build_chain(payloads):
    records, prev = [], GENESIS_HASH
    for seq, payload in enumerate(payloads, start=1):
        record_hash = compute_hash(prev, payload)
        records.append(ChainRecord(seq, prev, record_hash, payload))
        prev = record_hash
    return records


PAYLOADS = [
    {"step": "score_applicant", "decision": "allow"},
    {"step": "export_report", "decision": "deny", "reasons": ["contains SSN"]},
    {"step": "notify_customer", "decision": "allow"},
]


class TestCanonicalJson:
    def test_key_order_does_not_matter(self):
        assert canonical_json({"b": 1, "a": [1, {"d": 2, "c": 3}]}) == canonical_json(
            {"a": [1, {"c": 3, "d": 2}], "b": 1}
        )

    def test_output_is_compact_utf8(self):
        assert canonical_json({"name": "Nwatu ü"}) == '{"name":"Nwatu ü"}'.encode()

    def test_aware_datetimes_and_decimals_are_stringified(self):
        when = datetime(2026, 12, 1, 6, 0, tzinfo=UTC)
        out = canonical_json({"at": when, "amount": Decimal("1250.00")})
        assert out == b'{"amount":"1250.00","at":"2026-12-01T06:00:00+00:00"}'

    @pytest.mark.parametrize(
        "payload",
        [
            {"x": float("nan")},
            {"x": float("inf")},
            {"x": datetime(2026, 12, 1)},
            {"x": {1: "int key"}},
            {"x": object()},
        ],
    )
    def test_rejects_values_without_a_stable_form(self, payload):
        with pytest.raises(CanonicalizationError):
            canonical_json(payload)


class TestComputeHash:
    def test_is_deterministic_and_linked_to_previous(self):
        first = compute_hash(GENESIS_HASH, PAYLOADS[0])
        assert first == compute_hash(GENESIS_HASH, dict(reversed(PAYLOADS[0].items())))
        assert compute_hash(first, PAYLOADS[0]) != first

    def test_rejects_malformed_previous_hash(self):
        with pytest.raises(ValueError):
            compute_hash("abc", PAYLOADS[0])


class TestVerifyChain:
    def test_intact_chain_verifies(self):
        records = build_chain(PAYLOADS)
        result = verify_chain(records)
        assert result.ok
        assert result.checked == 3
        assert result.head_hash == records[-1].record_hash

    def test_empty_chain_verifies_to_genesis(self):
        result = verify_chain([])
        assert result.ok and result.checked == 0 and result.head_hash == GENESIS_HASH

    def test_detects_edited_payload(self):
        records = build_chain(PAYLOADS)
        tampered = records[1]
        records[1] = ChainRecord(
            tampered.seq,
            tampered.prev_hash,
            tampered.record_hash,
            {**tampered.payload, "decision": "allow"},
        )
        result = verify_chain(records)
        assert not result.ok
        assert result.first_bad_seq == 2
        assert "contents" in result.reason

    def test_detects_rehashed_record_breaking_the_next_link(self):
        records = build_chain(PAYLOADS)
        old = records[1]
        forged_payload = {**old.payload, "decision": "allow"}
        records[1] = ChainRecord(
            old.seq, old.prev_hash, compute_hash(old.prev_hash, forged_payload), forged_payload
        )
        result = verify_chain(records)
        assert not result.ok
        assert result.first_bad_seq == 3
        assert "prev_hash" in result.reason

    def test_detects_deleted_record(self):
        records = build_chain(PAYLOADS)
        del records[1]
        result = verify_chain(records)
        assert not result.ok and result.first_bad_seq == 3

    def test_verifies_a_slice_from_a_trusted_point(self):
        records = build_chain(PAYLOADS)
        result = verify_chain(records[1:], start_hash=records[0].record_hash, start_seq=2)
        assert result.ok and result.checked == 2


def test_format_timestamp_is_fixed_utc():
    from datetime import timedelta, timezone

    from pact.ledger import format_timestamp

    pacific = timezone(timedelta(hours=-8))
    assert format_timestamp(datetime(2026, 11, 30, 22, 0, tzinfo=pacific)) == (
        "2026-12-01T06:00:00.000000Z"
    )
    with pytest.raises(CanonicalizationError):
        format_timestamp(datetime(2026, 12, 1))
