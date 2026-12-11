from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pact.boundary import ScanError, classes_found, scan_and_redact
from pact.ledger import CanonicalizationError
from pact_service.ledger.models import DecisionRecord

from .serializers import RedactSerializer, StepSerializer
from .services import judge


def _body(judgement) -> dict:
    record = judgement.record
    return {
        "decision_id": record.seq,
        "outcome": record.outcome,
        "reasons": record.reasons,
        "policy_version": record.policy_version,
        "code_commit": record.code_commit,
        "record_hash": record.record_hash,
        "detected_classes": judgement.detected_classes,
    }


class _StepView(APIView):
    mode: str = ""

    def judge(self, request: Request):
        serializer = StepSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            return judge(mode=self.mode, **serializer.validated_data)
        except CanonicalizationError as exc:
            raise ValidationError({"context": str(exc)}) from exc


class GateView(_StepView):
    """Ask before a step runs. The pipeline must not run the step unless allowed."""

    mode = DecisionRecord.Mode.GATE
    required_scope = "gate"

    def post(self, request: Request) -> Response:
        judgement = self.judge(request)
        return Response({**_body(judgement), "allowed": judgement.allowed})


class WatchView(_StepView):
    """Report a step that already ran. PACT records whether policy allowed it."""

    mode = DecisionRecord.Mode.WATCH
    required_scope = "watch"

    def post(self, request: Request) -> Response:
        judgement = self.judge(request)
        violation = judgement.outcome not in ("allow", "recorded")
        return Response({**_body(judgement), "violation": violation}, status=202)


class RedactView(APIView):
    """Return a redacted copy of some data, so a pipeline can clean it before sending it on.

    Nothing is logged: this is a utility, not a decision.
    """

    required_scope = "gate"

    def post(self, request: Request) -> Response:
        serializer = RedactSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            redacted, findings = scan_and_redact(serializer.validated_data["data"])
        except ScanError as exc:
            raise ValidationError({"data": str(exc)}) from exc
        return Response(
            {
                "data": redacted,
                "detected_classes": classes_found(findings),
                "findings": [finding.as_dict() for finding in findings],
            }
        )
