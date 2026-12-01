"""Read access to the decision log.

There is deliberately no endpoint that writes a record directly: records
are written only by PACT itself, when a gate or watch call is evaluated, so the
log holds what PACT decided rather than what a caller claims.
"""

from django.utils.dateparse import parse_datetime
from rest_framework import generics
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import CursorPagination
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import DecisionRecord
from .serializers import DecisionRecordSerializer
from .services import verify_log


class SeqCursorPagination(CursorPagination):
    ordering = "seq"
    page_size = 100
    page_size_query_param = "page_size"
    max_page_size = 1000


def _parse_time(request: Request, name: str):
    raw = request.query_params.get(name)
    if raw is None:
        return None
    value = parse_datetime(raw)
    if value is None or value.tzinfo is None:
        raise ValidationError({name: "Use an ISO 8601 timestamp with a timezone."})
    return value


class DecisionListView(generics.ListAPIView):
    required_scope = "read"
    serializer_class = DecisionRecordSerializer
    pagination_class = SeqCursorPagination
    filter_fields = ("pipeline", "step", "run_id", "mode", "outcome")

    def get_queryset(self):
        queryset = DecisionRecord.objects.all()
        params = self.request.query_params
        for field in self.filter_fields:
            if field in params:
                queryset = queryset.filter(**{field: params[field]})
        since = _parse_time(self.request, "since")
        until = _parse_time(self.request, "until")
        if since:
            queryset = queryset.filter(recorded_at__gte=since)
        if until:
            queryset = queryset.filter(recorded_at__lt=until)
        return queryset


class DecisionDetailView(generics.RetrieveAPIView):
    required_scope = "read"
    serializer_class = DecisionRecordSerializer
    queryset = DecisionRecord.objects.all()
    lookup_field = "seq"


class VerifyLogView(APIView):
    required_scope = "read"

    def get(self, request: Request) -> Response:
        result = verify_log()
        return Response(result.as_dict(), status=200 if result.ok else 409)
