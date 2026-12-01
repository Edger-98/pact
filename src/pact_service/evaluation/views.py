from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pact.ledger import CanonicalizationError
from pact_service.ledger.models import DecisionRecord

from .serializers import StepSerializer
from .services import judge


def _body(judgement) -> dict:
    record = judgement.record
    return {
        "decision_id": record.seq,
        "outcome": record.outcome,
        "reasons": record.reasons,
        "policy_version": record.policy_version,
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
