"""Write an evidence report for a time window, as Markdown or JSON."""

import json

from django.core.management.base import BaseCommand, CommandError
from django.utils.dateparse import parse_datetime

from pact.evidence import render_markdown
from pact_service.reports.services import evidence_report


def _time(value, name):
    if value is None:
        return None
    parsed = parse_datetime(value)
    if parsed is None or parsed.tzinfo is None:
        raise CommandError(f"--{name} must be an ISO 8601 timestamp with a timezone")
    return parsed


class Command(BaseCommand):
    help = "Write an evidence report mapped to NIST AI RMF and OMB M-25-21."

    def add_arguments(self, parser):
        parser.add_argument("--since", help="start of the window, inclusive")
        parser.add_argument("--until", help="end of the window, exclusive")
        parser.add_argument("--format", choices=["markdown", "json"], default="markdown")

    def handle(self, *args, **options):
        report = evidence_report(_time(options["since"], "since"), _time(options["until"], "until"))
        if options["format"] == "json":
            self.stdout.write(json.dumps(report, indent=2, sort_keys=True))
        else:
            self.stdout.write(render_markdown(report), ending="")
        if not report["summary"]["chain_ok"]:
            raise CommandError("the decision log failed chain verification")
