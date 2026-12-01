"""Database triggers that make the decision log append-only.

The ORM already refuses updates and deletes. These triggers refuse them for
raw SQL, admin tools and anyone else with a database connection. Only a role
that can drop triggers can get around them, and the hash chain still exposes
any change it makes.
"""

from django.db import migrations

TABLE = "pact_ledger_decisionrecord"

POSTGRES_FORWARD = [
    """
    CREATE OR REPLACE FUNCTION pact_ledger_block_mutation() RETURNS trigger AS $$
    BEGIN
        RAISE EXCEPTION 'PACT decision log is append-only: % is not allowed', TG_OP
            USING ERRCODE = 'insufficient_privilege';
    END;
    $$ LANGUAGE plpgsql;
    """,
    f"""
    CREATE TRIGGER pact_ledger_no_update_delete
        BEFORE UPDATE OR DELETE ON {TABLE}
        FOR EACH ROW EXECUTE FUNCTION pact_ledger_block_mutation();
    """,
    f"""
    CREATE TRIGGER pact_ledger_no_truncate
        BEFORE TRUNCATE ON {TABLE}
        FOR EACH STATEMENT EXECUTE FUNCTION pact_ledger_block_mutation();
    """,
]

POSTGRES_REVERSE = [
    f"DROP TRIGGER IF EXISTS pact_ledger_no_truncate ON {TABLE};",
    f"DROP TRIGGER IF EXISTS pact_ledger_no_update_delete ON {TABLE};",
    "DROP FUNCTION IF EXISTS pact_ledger_block_mutation();",
]

SQLITE_FORWARD = [
    f"""
    CREATE TRIGGER pact_ledger_no_update BEFORE UPDATE ON {TABLE}
    BEGIN SELECT RAISE(ABORT, 'PACT decision log is append-only: UPDATE is not allowed'); END;
    """,
    f"""
    CREATE TRIGGER pact_ledger_no_delete BEFORE DELETE ON {TABLE}
    BEGIN SELECT RAISE(ABORT, 'PACT decision log is append-only: DELETE is not allowed'); END;
    """,
]

SQLITE_REVERSE = [
    "DROP TRIGGER IF EXISTS pact_ledger_no_update;",
    "DROP TRIGGER IF EXISTS pact_ledger_no_delete;",
]

STATEMENTS = {
    "postgresql": (POSTGRES_FORWARD, POSTGRES_REVERSE),
    "sqlite": (SQLITE_FORWARD, SQLITE_REVERSE),
}


def _run(schema_editor, forward: bool) -> None:
    vendor = schema_editor.connection.vendor
    if vendor not in STATEMENTS:
        raise RuntimeError(f"No append-only triggers defined for database vendor {vendor!r}.")
    for sql in STATEMENTS[vendor][0 if forward else 1]:
        # params=None keeps the driver from treating % in the SQL as a placeholder.
        schema_editor.execute(sql, params=None)


def create_triggers(apps, schema_editor):
    _run(schema_editor, forward=True)


def drop_triggers(apps, schema_editor):
    _run(schema_editor, forward=False)


class Migration(migrations.Migration):
    dependencies = [("pact_ledger", "0001_decision_record")]

    operations = [migrations.RunPython(create_triggers, drop_triggers)]
