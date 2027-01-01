"""Give each program an account in the database that can do only what it needs.

On your own computer, the application uses the account that owns the tables, and may do everything.
In a real installation, this one is only for commands and for changes of the tables. The server gets
"handbook_server", the worker "handbook_worker", and the backups "handbook_backup". So a mistake in
our code, or somebody who has broken in, can do less harm: the server cannot change what is written
in the record, and cannot read a piece of the handbook without saying for whom. The backups must
read everything, but can change nothing.

"handbook accounts" sets all of this. Run it after each change of the tables: a new table is closed
for the server and the worker until it has a line here.
"""

from collections.abc import Mapping

import psycopg
from psycopg import sql

from handbook_assistant.database import explain_problems
from handbook_assistant.errors import SettingsError
from handbook_assistant.settings import Settings

SERVER = "handbook_server"
WORKER = "handbook_worker"
BACKUP = "handbook_backup"

# What each account may do with each table, in the words of the database. Names in brackets are the
# only columns that it may use in this way.
#
# To lock a row, an account must be allowed to change something in it. So the worker, which locks
# each old row before it deletes it, gets this right for the least important column.
RIGHTS: Mapping[str, Mapping[str, str]] = {
    SERVER: {
        "access_rules": "SELECT",
        "documents": "SELECT, DELETE",
        "chunks": "SELECT",  # and only what the policy below lets through
        "jobs": "SELECT, INSERT, UPDATE",
        # It cannot let a blocked user in again.
        "users": "SELECT, INSERT (id, issuer, subject, name, email),"
        " UPDATE (name, email, last_login_at)",
        "sessions": "SELECT, INSERT, UPDATE (last_used_at), DELETE",
        "conversations": "SELECT, INSERT, UPDATE (last_used_at), DELETE",
        "exchanges": "SELECT, INSERT, UPDATE (is_helpful, rating_reason, rating_comment, rated_at)",
        "usage": "SELECT, INSERT, UPDATE",
        "tickets": "SELECT, INSERT, UPDATE (closed_at)",
        "leave_requests": "SELECT, INSERT, UPDATE (state, decided_by, decided_at, reason)",
        # It can add a line, but not choose its time. And it can never change or delete one.
        "audit_events": "SELECT, INSERT (user_id, action, about)",
        "backups": "SELECT",
    },
    WORKER: {
        "access_rules": "SELECT, INSERT, DELETE",
        "documents": "SELECT, INSERT, DELETE",
        "chunks": "SELECT, INSERT, DELETE",
        "jobs": "SELECT, INSERT, UPDATE, DELETE",
        # It deletes what is too old. For this it needs the dates, but not the names, the questions
        # or the texts.
        "users": "SELECT (id, last_login_at, is_blocked), UPDATE (last_login_at), DELETE",
        "sessions": "SELECT (token_hash, user_id, created_at), UPDATE (last_used_at), DELETE",
        "conversations": "SELECT (id, last_used_at), UPDATE (last_used_at), DELETE",
        "tickets": "SELECT (id, closed_at), UPDATE (closed_at), DELETE",
        "leave_requests": "SELECT (id, last_day), UPDATE (last_day), DELETE",
        "audit_events": "SELECT (id, happened_at), INSERT (user_id, action, about), DELETE",
    },
    # It also reads everything: see set_accounts.
    BACKUP: {
        "backups": "INSERT",
    },
}

# The second lock. The first one is READABLE in chunk_store.py, a part of every search. If somebody
# forgets it one day, the database still hides what the reader may not read. "handbook.names" holds
# the groups of the reader. The server sets it for each search, and without it there is nothing.
# The question goes to "documents" only once for each search, and not once for each piece.
MAY_READ = """
    document_id IN (
        SELECT documents.id FROM documents JOIN access_rules USING (folder)
        WHERE readers && nullif(current_setting('handbook.names', true), '')::text[]
    )
"""

# For each table with this kind of lock: who may do what with which rows. Whoever has no line here
# sees an empty table. The owner of the tables is not affected.
POLICIES: Mapping[str, Mapping[str, tuple[str, str, str]]] = {
    "chunks": {
        "server_reads_for_somebody": (SERVER, "SELECT", f"USING ({MAY_READ})"),
        "worker_stores": (WORKER, "ALL", "USING (true)"),
    },
    "audit_events": {
        "server_reads": (SERVER, "SELECT", "USING (true)"),
        "server_adds": (SERVER, "INSERT", "WITH CHECK (true)"),
        "worker_reads": (WORKER, "SELECT", "USING (true)"),
        "worker_adds": (WORKER, "INSERT", "WITH CHECK (true)"),
        # KEEP_AUDIT_DAYS is at least 1. So nobody who has taken over the worker can remove the
        # traces of today.
        "worker_deletes_old": (
            WORKER,
            "DELETE",
            "USING (happened_at < now() - interval '23 hours')",
        ),
    },
}


def set_accounts(connection: psycopg.Connection, settings: Settings) -> None:
    """Create the accounts, or bring them up to date. All of it happens, or nothing."""
    passwords = {
        SERVER: settings.database_server_password.get_secret_value(),
        WORKER: settings.database_worker_password.get_secret_value(),
        BACKUP: settings.database_backup_password.get_secret_value(),
    }
    if not all(passwords.values()):
        raise SettingsError(
            "Choose DATABASE_SERVER_PASSWORD, DATABASE_WORKER_PASSWORD and "
            "DATABASE_BACKUP_PASSWORD, the passwords of the three accounts."
        )
    with explain_problems(), connection.transaction():
        for account, password in passwords.items():
            _set_account(connection, account, password)
        # A backup with holes would be worse than none. So this account may read every table, also
        # a new one, and no lock on single rows hides something from it.
        reader = sql.Identifier(BACKUP)
        connection.execute(sql.SQL("GRANT pg_read_all_data TO {}").format(reader))
        connection.execute(sql.SQL("ALTER ROLE {} BYPASSRLS").format(reader))
        for table, policies in POLICIES.items():
            _set_policies(connection, table, policies)


def _set_account(connection: psycopg.Connection, account: str, password: str) -> None:
    name = sql.Identifier(account)
    exists = connection.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [account]).fetchone()
    if not exists:
        connection.execute(sql.SQL("CREATE ROLE {}").format(name))
    # Only a fingerprint of the password travels, so it can never appear in a log of the database.
    secret = connection.pgconn.encrypt_password(
        password.encode(), account.encode(), b"scram-sha-256"
    ).decode()
    connection.execute(sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(name, secret))

    # First take everything away. So this list is always complete, also after a right was removed.
    connection.execute(sql.SQL("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {}").format(name))
    for table, rights in RIGHTS[account].items():
        connection.execute(
            sql.SQL("GRANT {} ON {} TO {}").format(
                sql.SQL(rights),  # only our own texts from above
                sql.Identifier(table),
                name,
            )
        )


def _set_policies(
    connection: psycopg.Connection, table: str, policies: Mapping[str, tuple[str, str, str]]
) -> None:
    place = sql.Identifier(table)
    connection.execute(sql.SQL("ALTER TABLE {} ENABLE ROW LEVEL SECURITY").format(place))
    old = connection.execute("SELECT policyname FROM pg_policies WHERE tablename = %s", [table])
    for (policy,) in old.fetchall():
        connection.execute(sql.SQL("DROP POLICY {} ON {}").format(sql.Identifier(policy), place))
    for policy, (account, action, rows) in policies.items():
        connection.execute(
            sql.SQL("CREATE POLICY {} ON {} FOR {} TO {} {}").format(
                sql.Identifier(policy),
                place,
                sql.SQL(action),  # only our own texts from above
                sql.Identifier(account),
                sql.SQL(rows),
            )
        )
