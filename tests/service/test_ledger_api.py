from datetime import UTC, datetime, timedelta

import pytest
from django.db import connection
from rest_framework.test import APIClient

from pact_service.ledger.models import DecisionRecord
from pact_service.ledger.services import append_decision

pytestmark = pytest.mark.django_db


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def log():
    return [
        append_decision(pipeline="loans", step="score", mode="gate", outcome="allow", run_id="r1"),
        append_decision(pipeline="loans", step="export", mode="gate", outcome="deny", run_id="r1"),
        append_decision(
            pipeline="kyc", step="match", mode="watch", outcome="recorded", run_id="r2"
        ),
    ]


def test_list_returns_records_in_chain_order(client, log):
    body = client.get("/v1/decisions").json()
    assert [r["seq"] for r in body["results"]] == [1, 2, 3]
    assert body["results"][1]["prev_hash"] == log[0].record_hash


def test_list_filters_by_field(client, log):
    body = client.get("/v1/decisions", {"pipeline": "loans", "outcome": "deny"}).json()
    assert [r["step"] for r in body["results"]] == ["export"]


def test_list_filters_by_time_window(client, log):
    future = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    assert client.get("/v1/decisions", {"since": future}).json()["results"] == []
    assert len(client.get("/v1/decisions", {"until": future}).json()["results"]) == 3


def test_list_rejects_naive_timestamps(client, log):
    response = client.get("/v1/decisions", {"since": "2026-12-01T00:00:00"})
    assert response.status_code == 400


def test_list_paginates_with_a_cursor(client, log):
    first = client.get("/v1/decisions", {"page_size": 2}).json()
    assert [r["seq"] for r in first["results"]] == [1, 2]
    second = client.get(first["next"]).json()
    assert [r["seq"] for r in second["results"]] == [3]


def test_detail_by_sequence_number(client, log):
    assert client.get("/v1/decisions/2").json()["step"] == "export"
    assert client.get("/v1/decisions/99").status_code == 404


def test_log_cannot_be_written_or_changed_over_http(client, log):
    assert client.post("/v1/decisions", {}, format="json").status_code == 405
    assert client.delete("/v1/decisions/1").status_code == 405
    assert client.patch("/v1/decisions/1", {}, format="json").status_code == 405


def test_verify_reports_an_intact_chain(client, log):
    body = client.get("/v1/decisions/verify").json()
    assert body == {
        "ok": True,
        "checked": 3,
        "head_hash": log[-1].record_hash,
        "first_bad_seq": None,
        "reason": None,
    }


@pytest.mark.skipif(connection.vendor != "postgresql", reason="needs Postgres trigger control")
def test_verify_flags_tampering_done_around_the_triggers(client, log):
    table = DecisionRecord._meta.db_table
    with connection.cursor() as cursor:
        # The table owner can switch the trigger off; the hash chain still catches it.
        cursor.execute(f"ALTER TABLE {table} DISABLE TRIGGER pact_ledger_no_update_delete")
        cursor.execute(f"UPDATE {table} SET outcome = 'allow' WHERE seq = 2")
        cursor.execute(f"ALTER TABLE {table} ENABLE TRIGGER pact_ledger_no_update_delete")
    response = client.get("/v1/decisions/verify")
    assert response.status_code == 409
    assert response.json()["first_bad_seq"] == 2
