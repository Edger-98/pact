from django.core.management.base import BaseCommand, CommandError

from pact_service.access.models import SCOPES, ApiKey


class Command(BaseCommand):
    help = "Issue a PACT API key. The key is printed once and cannot be shown again."

    def add_arguments(self, parser):
        parser.add_argument("name", help="A unique name, for example the pipeline it belongs to.")
        parser.add_argument(
            "--scope", action="append", choices=SCOPES, required=True, help="Repeat for each scope."
        )

    def handle(self, *args, **options):
        if ApiKey.objects.filter(name=options["name"]).exists():
            raise CommandError(f"An API key named {options['name']!r} already exists.")
        key, raw_key = ApiKey.issue(options["name"], options["scope"])
        self.stderr.write(f"Issued {key}. Store this key now; it will not be shown again.")
        self.stdout.write(raw_key)
