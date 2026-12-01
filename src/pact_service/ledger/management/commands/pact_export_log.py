"""Export the decision log as JSON Lines for offline verification.

Each line is one record. An auditor can check the export with
``pact.ledger.verify_chain`` without access to the database.
"""

import json

from django.core.management.base import BaseCommand

from pact_service.ledger.models import DecisionRecord
from pact_service.ledger.serializers import DecisionRecordSerializer


class Command(BaseCommand):
    help = "Write the decision log to stdout as JSON Lines, in chain order."

    def handle(self, *args, **options):
        for record in DecisionRecord.objects.order_by("seq").iterator(chunk_size=1000):
            data = DecisionRecordSerializer(record).data
            self.stdout.write(json.dumps(data, sort_keys=True, ensure_ascii=False))
