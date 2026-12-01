"""The database itself refuses to change logged decisions."""

import pytest
from django.db import DatabaseError, connection, transaction

from pact_service.ledger.models import DecisionRecord
from pact_service.ledger.services import append_decision

pytestmark = pytest.mark.django_db

TABLE = DecisionRecord._meta.db_table


@pytest.fixture
def record():
    return append_decision(pipeline="loan_underwriting", step="score", mode="gate", outcome="deny")


def run_sql(sql, params=()):
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(sql, params)


def test_raw_update_is_blocked(record):
    with pytest.raises(DatabaseError, match="append-only"):
        run_sql(f"UPDATE {TABLE} SET outcome = 'allow' WHERE id = %s", [record.pk])
    assert DecisionRecord.objects.get(pk=record.pk).outcome == "deny"


def test_raw_delete_is_blocked(record):
    with pytest.raises(DatabaseError, match="append-only"):
        run_sql(f"DELETE FROM {TABLE} WHERE id = %s", [record.pk])
    assert DecisionRecord.objects.filter(pk=record.pk).exists()


@pytest.mark.skipif(connection.vendor != "postgresql", reason="TRUNCATE exists only on Postgres")
def test_truncate_is_blocked(record):
    with pytest.raises(DatabaseError, match="append-only"):
        run_sql(f"TRUNCATE {TABLE}")
    assert DecisionRecord.objects.count() == 1


def test_inserts_still_work(record):
    append_decision(pipeline="loan_underwriting", step="notify", mode="watch", outcome="recorded")
    assert DecisionRecord.objects.count() == 2
