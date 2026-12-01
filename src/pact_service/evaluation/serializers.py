import json

from django.core.validators import RegexValidator
from rest_framework import serializers

from pact.boundary import ScanError, scan

_name = RegexValidator(
    r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}$",
    "Use letters, digits and . _ : / - (up to 200 characters).",
)

MAX_CONTEXT_BYTES = 64 * 1024


class StepSerializer(serializers.Serializer):
    pipeline = serializers.CharField(max_length=200, validators=[_name])
    step = serializers.CharField(max_length=200, validators=[_name])
    run_id = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    context = serializers.DictField(required=False, default=dict)

    def validate_context(self, value):
        size = len(json.dumps(value, default=str).encode("utf-8"))
        if size > MAX_CONTEXT_BYTES:
            raise serializers.ValidationError(
                f"Context is {size} bytes; the limit is {MAX_CONTEXT_BYTES}."
            )
        if "step" in value and not isinstance(value["step"], dict):
            raise serializers.ValidationError("context.step must be an object.")
        if "data" in value and not isinstance(value["data"], dict):
            raise serializers.ValidationError("context.data must be an object.")
        if "pact_boundary" in value:
            raise serializers.ValidationError("context.pact_boundary is reserved for PACT.")
        try:
            scan(value)
        except ScanError as exc:
            raise serializers.ValidationError(str(exc)) from exc
        return value


class RedactSerializer(serializers.Serializer):
    data = serializers.JSONField()

    def validate_data(self, value):
        size = len(json.dumps(value, default=str).encode("utf-8"))
        if size > MAX_CONTEXT_BYTES:
            raise serializers.ValidationError(
                f"Data is {size} bytes; the limit is {MAX_CONTEXT_BYTES}."
            )
        return value
