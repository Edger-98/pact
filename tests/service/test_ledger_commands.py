import json
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection

from pact.ledger import chain_record_from_export, verify_chain
from pact_service.ledger.models import DecisionRecord
from pact_service.ledger.services import append_decision

pytestmark = pytest.mark.django_db


@pytest.fixture
def log():
    return [
        append_decision(
            pipeline="loans",
            step=f"step{i}",
            mode="gate",
            outcome="allow",
            context={"amount": 1000 + i, "at": "2026-12-01"},
        )
        for i in range(3)
    ]


def test_verify_command_reports_intact_chain(log):
    out = StringIO()
    call_command("pact_verify_log", stdout=out)
    assert "Chain intact: 3 records" in out.getvalue()


def test_verify_command_json_output(log):
    out = StringIO()
    call_command("pact_verify_log", "--json", stdout=out)
    assert json.loads(out.getvalue())["ok"] is True


@pytest.mark.skipif(connection.vendor != "postgresql", reason="needs Postgres trigger control")
def test_verify_command_fails_on_tampering(log):
    table = DecisionRecord._meta.db_table
    with connection.cursor() as cursor:
        cursor.execute(f"ALTER TABLE {table} DISABLE TRIGGER pact_ledger_no_update_delete")
        cursor.execute(f"DELETE FROM {table} WHERE seq = 2")
        cursor.execute(f"ALTER TABLE {table} ENABLE TRIGGER pact_ledger_no_update_delete")
    with pytest.raises(CommandError, match="Chain broken at record 3"):
        call_command("pact_verify_log", stdout=StringIO())


def test_export_verifies_offline_with_the_core_library(log):
    out = StringIO()
    call_command("pact_export_log", stdout=out)
    rows = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [row["seq"] for row in rows] == [1, 2, 3]
    result = verify_chain(chain_record_from_export(row) for row in rows)
    assert result.ok and result.head_hash == log[-1].record_hash
