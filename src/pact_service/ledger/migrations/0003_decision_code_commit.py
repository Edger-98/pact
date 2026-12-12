"""Record the git commit of the code that made each decision.

The column is nullable and added without a default, so existing rows are not
rewritten: the append-only triggers stay in place and old records keep the
hashes they were written with. Null means "logged before commit tracking".
"""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("pact_ledger", "0002_append_only_triggers"),
    ]

    operations = [
        migrations.AddField(
            model_name="decisionrecord",
            name="code_commit",
            field=models.CharField(blank=True, editable=False, max_length=64, null=True),
        ),
    ]
