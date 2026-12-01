from rest_framework import serializers

from .models import DecisionRecord


class DecisionRecordSerializer(serializers.ModelSerializer):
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
            "prev_hash",
            "record_hash",
        ]
        read_only_fields = fields
