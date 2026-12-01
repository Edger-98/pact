from rest_framework.renderers import BaseRenderer, JSONRenderer
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from pact.evidence import render_markdown
from pact_service.ledger.views import _parse_time

from .services import evidence_report


class MarkdownReportRenderer(BaseRenderer):
    media_type = "text/markdown"
    format = "md"
    charset = "utf-8"

    def render(self, data, accepted_media_type=None, renderer_context=None):
        if isinstance(data, dict) and "controls" in data:
            return render_markdown(data).encode("utf-8")
        # Errors (bad parameters, missing key) come back as plain text.
        return "\n".join(f"{k}: {v}" for k, v in (data or {}).items()).encode("utf-8")


class EvidenceReportView(APIView):
    """GET /v1/reports/evidence?since=...&until=...  (add format=md for Markdown)"""

    required_scope = "read"
    renderer_classes = [JSONRenderer, MarkdownReportRenderer]

    def get(self, request: Request) -> Response:
        return Response(
            evidence_report(_parse_time(request, "since"), _parse_time(request, "until"))
        )
