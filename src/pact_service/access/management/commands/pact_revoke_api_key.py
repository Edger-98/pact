from django.core.management.base import BaseCommand, CommandError

from pact_service.access.models import ApiKey


class Command(BaseCommand):
    help = "Revoke a PACT API key by name."

    def add_arguments(self, parser):
        parser.add_argument("name")

    def handle(self, *args, **options):
        updated = ApiKey.objects.filter(name=options["name"], is_active=True).update(
            is_active=False
        )
        if not updated:
            raise CommandError(f"No active API key named {options['name']!r}.")
        self.stdout.write(f"Revoked {options['name']}.")
