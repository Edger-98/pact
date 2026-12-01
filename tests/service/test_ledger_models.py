import pytest

from pact.ledger import GENESIS_HASH
from pact_service.ledger.models import AppendOnlyError, DecisionRecord
from pact_service.ledger.services import append_decision, verify_log

pytestmark = pytest.mark.django_db


def append(step="score_applicant", outcome="allow", **extra):
    return append_decision(
        pipeline="loan_underwriting", step=step, mode="gate", outcome=outcome, **extra
    )


def test_first_record_links_to_genesis():
    record = append()
    assert record.seq == 1
    assert record.prev_hash == GENESIS_HASH
    assert len(record.record_hash) == 64


def test_records_chain_in_order():
    first = append()
    second = append(step="export_report", outcome="deny", reasons=["contains SSN"])
    assert second.seq == 2
    assert second.prev_hash == first.record_hash


def test_stored_records_verify_after_reload():
    append(context={"amount": 1250.5, "applicant": {"state": "CA"}, "flags": [1, 2]})
    append(step="notify_customer", evaluations=[{"rule": "no_pii_export", "result": "pass"}])
    result = verify_log()
    assert result.ok
    assert result.checked == 2
    assert result.head_hash == DecisionRecord.objects.get(seq=2).record_hash


def test_orm_refuses_updates_and_deletes():
    record = append()
    record.outcome = "deny"
    with pytest.raises(AppendOnlyError):
        record.save()
    with pytest.raises(AppendOnlyError):
        record.delete()
    with pytest.raises(AppendOnlyError):
        DecisionRecord.objects.filter(pk=record.pk).update(outcome="deny")
    with pytest.raises(AppendOnlyError):
        DecisionRecord.objects.all().delete()


def test_invalid_mode_is_rejected():
    from django.core.exceptions import ValidationError

    with pytest.raises(ValidationError):
        append_decision(pipeline="p", step="s", mode="sometimes", outcome="allow")
    assert DecisionRecord.objects.count() == 0
