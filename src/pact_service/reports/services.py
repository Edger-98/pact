"""Evidence reports over the stored decision log."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pact.evidence import build_report
from pact.ledger import format_timestamp
from pact_service.access.models import ApiKey
from pact_service.ledger.models import DecisionRecord
from pact_service.ledger.serializers import DecisionRecordSerializer
from pact_service.ledger.services import verify_log
from pact_service.policies.models import PolicyVersion


def evidence_report(since: datetime | None = None, until: datetime | None = None) -> dict[str, Any]:
    """Build the evidence report for records in [since, until).

    The chain is always verified end to end, because a window can only be
    trusted if the whole chain it sits in is intact.
    """
    records = DecisionRecord.objects.order_by("seq")
    if since:
        records = records.filter(recorded_at__gte=since)
    if until:
        records = records.filter(recorded_at__lt=until)

    policies = PolicyVersion.objects.filter(is_active=True).order_by("policy_id")
    keys = ApiKey.objects.all()
    return build_report(
        (DecisionRecordSerializer(r).data for r in records.iterator(chunk_size=1000)),
        verification=verify_log().as_dict(),
        since=format_timestamp(since) if since else None,
        until=format_timestamp(until) if until else None,
        generated_at=format_timestamp(datetime.now(UTC)),
        policies=[
            {"policy_id": p.policy_id, "version": p.version, "digest": p.digest} for p in policies
        ],
        api_keys={
            "active": keys.filter(is_active=True).count(),
            "revoked": keys.filter(is_active=False).count(),
        },
    )
