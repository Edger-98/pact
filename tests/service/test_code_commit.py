"""Every decision names the git commit of the code that made it."""

import dataclasses
import json
from datetime import UTC, datetime
from io import StringIO

import pytest
from django.core.management import call_command
from django.db import connection

from pact.ledger import GENESIS_HASH, chain_record_from_export, compute_hash, verify_chain
from pact_service.ledger.models import DecisionRecord
from pact_service.ledger.services import append_decision, verify_log
from pact_service.reports.services import evidence_report

pytestmark = pytest.mark.django_db

COMMIT = "1f" * 20


def decide(**fields):
    return append_decision(pipeline="loans", step="score", mode="gate", outcome="allow", **fields)


def legacy_record(seq, prev_hash):
    """A record as written before PACT tracked commits: no code_commit, hashed without it."""
    record = DecisionRecord(
        seq=seq,
        recorded_at=datetime(2026, 12, 1, 9, 0, seq, tzinfo=UTC),
        pipeline="loans",
        step="old",
        mode="gate",
        outcome="allow",
        code_commit=None,
        prev_hash=prev_hash,
    )
    record.record_hash = compute_hash(prev_hash, record.payload())
    record.save(force_insert=True)
    return record


def test_decision_records_the_stamped_commit(settings):
    settings.PACT_CODE_COMMIT = COMMIT
    record = decide()
    assert record.code_commit == COMMIT
    assert record.payload()["code_commit"] == COMMIT
    assert verify_log().ok


def test_missing_commit_is_recorded_as_unknown(settings):
    settings.PACT_CODE_COMMIT = "unknown"
    assert decide().code_commit == "unknown"


def test_malformed_commit_is_stored_as_unknown():
    assert decide(code_commit="not-a-commit").code_commit == "unknown"
    assert decide(code_commit=COMMIT.upper()).code_commit == COMMIT


def test_the_hash_covers_the_commit(settings):
    settings.PACT_CODE_COMMIT = COMMIT
    chain = [decide().as_chain_record() for _ in range(2)]
    forged = dataclasses.replace(chain[0], payload={**chain[0].payload, "code_commit": "0" * 40})
    result = verify_chain([forged, chain[1]])
    assert not result.ok and result.first_bad_seq == 1


def test_old_records_without_a_commit_still_verify(settings):
    first = legacy_record(1, GENESIS_HASH)
    assert "code_commit" not in first.payload()
    settings.PACT_CODE_COMMIT = COMMIT
    decide()
    assert verify_log().ok

    out = StringIO()
    call_command("pact_export_log", stdout=out)
    rows = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [row["code_commit"] for row in rows] == [None, COMMIT]
    assert verify_chain(chain_record_from_export(row) for row in rows).ok


def test_gate_response_names_the_commit(api_client, lending_source, settings):
    from pact_service.policies.services import save_policy

    settings.PACT_CODE_COMMIT = COMMIT
    save_policy(lending_source, activate=True)
    response = api_client("gate").post(
        "/v1/gate", {"pipeline": "loans", "step": "notify", "context": {}}, format="json"
    )
    assert response.status_code == 200, response.json()
    assert response.json()["code_commit"] == COMMIT


def test_report_flags_decisions_with_no_commit(settings):
    legacy_record(1, GENESIS_HASH)
    settings.PACT_CODE_COMMIT = "unknown"
    decide()
    settings.PACT_CODE_COMMIT = COMMIT
    decide()

    report = evidence_report()
    (gap,) = report["gaps"]
    assert (gap["decisions"], gap["recorded_unknown"], gap["logged_before_tracking"]) == (2, 1, 1)
    assert (gap["first_seq"], gap["last_seq"]) == (1, 2)
    code = next(c for c in report["controls"] if c["id"] == "PACT-CODE-1")
    assert code["facts"]["decisions_traced_to_a_commit"] == 1


@pytest.mark.skipif(connection.vendor != "postgresql", reason="Postgres trigger check")
def test_append_only_triggers_survive_the_migration():
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT tgname FROM pg_trigger WHERE tgrelid = %s::regclass AND NOT tgisinternal",
            [DecisionRecord._meta.db_table],
        )
        names = {row[0] for row in cursor.fetchall()}
    assert {"pact_ledger_no_update_delete", "pact_ledger_no_truncate"} <= names
