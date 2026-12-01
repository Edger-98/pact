"""Verify the decision log from the command line.

Exit status is 0 when the chain is intact and 1 when it is not, so the
command can run on a schedule or in an auditor's script.
"""

import json

from django.core.management.base import BaseCommand, CommandError

from pact_service.ledger.services import verify_log


class Command(BaseCommand):
    help = "Re-walk the decision log and check every hash and link."

    def add_arguments(self, parser):
        parser.add_argument("--json", action="store_true", help="Print the result as JSON.")

    def handle(self, *args, **options):
        result = verify_log()
        if options["json"]:
            self.stdout.write(json.dumps(result.as_dict()))
        elif result.ok:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Chain intact: {result.checked} records, head {result.head_hash}"
                )
            )
        if not result.ok:
            raise CommandError(
                f"Chain broken at record {result.first_bad_seq}: {result.reason} "
                f"({result.checked} records verified before it)",
                returncode=1,
            )
