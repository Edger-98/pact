from rest_framework import serializers

from .models import PolicyVersion


class PolicyVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PolicyVersion
        fields = [
            "policy_id",
            "version",
            "description",
            "digest",
            "is_active",
            "created_at",
            "activated_at",
            "source",
        ]
        read_only_fields = fields


class PolicyUploadSerializer(serializers.Serializer):
    source = serializers.CharField(max_length=256 * 1024, trim_whitespace=False)
    activate = serializers.BooleanField(default=False)
