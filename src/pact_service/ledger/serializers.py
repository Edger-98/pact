from rest_framework import serializers

from pact.ledger import format_timestamp

from .models import DecisionRecord


class DecisionRecordSerializer(serializers.ModelSerializer):
    # The exact string the hash covers, so API output and exports verify offline.
    recorded_at = serializers.SerializerMethodField()

    def get_recorded_at(self, obj: DecisionRecord) -> str:
        return format_timestamp(obj.recorded_at)

    class Meta:
        model = DecisionRecord
        fields = [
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
            "code_commit",
            "prev_hash",
            "record_hash",
        ]
        read_only_fields = fields
