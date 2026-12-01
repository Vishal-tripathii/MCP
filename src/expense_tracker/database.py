"""Connecting to PostgreSQL: where the address comes from, and how to open a connection.

To talk to a database a program needs a *driver*: a library that speaks the
database's network protocol. For PostgreSQL in Python that is `psycopg`.

The address is one line of text, a "connection URL":

    postgresql://expense_app@localhost:5432/expenses
                 └── user ──┘ └─ host ─┘└port┘└ database ┘

It is never written in the code. It comes from the environment variable
EXPENSE_DATABASE_URL, for two reasons: the same code must work against any
database (yours, a test one, a real one later), and a real address contains a
password, which must not end up in a file that gets committed.

Check the connection with:  python -m expense_tracker.database
"""

import os
import sys

import psycopg
from dotenv import dotenv_values, find_dotenv
from psycopg import conninfo

DATABASE_URL_VARIABLE = "EXPENSE_DATABASE_URL"

# Give up if the database does not answer within this many seconds.
CONNECT_TIMEOUT_SECONDS = 5

# Hosts that mean "this same computer". Traffic to them never leaves the machine.
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
# sslmode values under which the connection is encrypted.
ENCRYPTED_SSL_MODES = {"require", "verify-ca", "verify-full"}


# ---- Reading settings from the project's .env file ---------------------------
#
# An environment variable set with `export` lives only in the terminal window
# where it was typed. Start the server from another window and the database
# address is missing, so it would quietly fall back to memory. To make the
# address stick, it can be written once in a file named `.env` in the project
# folder (git-ignored, never committed):
#
#     EXPENSE_DATABASE_URL=postgresql://expense_app@localhost:5432/expenses
#
# The server reads that file every time it starts, from any terminal.

# The only settings taken from the file. An allow-list: the file may hold other
# things (such as the LLM token used by the client), and the server has no
# business loading those into its own environment.
ENV_FILE_KEYS = ("EXPENSE_DATABASE_URL", "EXPENSE_TIMEZONE")

# Optional: the path of a different file to read, or empty to read no file.
ENV_FILE_VARIABLE = "EXPENSE_ENV_FILE"


def load_env_file() -> None:
    """Fill in settings from the .env file, for those not already set.

    Call once at startup, before anything reads its settings. A real
    environment variable always wins over the file, so `export` and one-off
    overrides keep working. No file is fine: nothing happens.
    """
    explicit = os.environ.get(ENV_FILE_VARIABLE)
    if explicit is not None:
        path = explicit.strip()  # "" means: read no file at all
    else:
        # Search upward from this file's folder, which finds the project's .env
        # whatever directory the server was started from.
        path = find_dotenv()
    if not path:
        return

    # dotenv_values only reads and parses; it changes nothing by itself. We
    # then copy across just the keys on our allow-list.
    values = dotenv_values(path)
    for key in ENV_FILE_KEYS:
        value = values.get(key)
        if value:
            os.environ.setdefault(key, value)  # setdefault: never overwrite a real variable


class DatabaseConfigError(Exception):
    """The database setting is missing or unsafe. The message is safe to show."""


class DatabaseUnavailableError(Exception):
    """The database could not be reached. The message is safe to show."""


def get_database_url() -> str:
    """Read the connection URL from the environment and check it.

    Raises DatabaseConfigError when it is missing, unreadable, or would send
    data to another machine without encryption.
    """
    url = os.environ.get(DATABASE_URL_VARIABLE, "").strip()
    if not url:
        raise DatabaseConfigError(
            f"{DATABASE_URL_VARIABLE} is not set. Put it in the project's .env file, e.g. "
            f"{DATABASE_URL_VARIABLE}=postgresql://expense_app@localhost:5432/expenses"
        )

    try:
        parts = conninfo.conninfo_to_dict(url)
    except psycopg.ProgrammingError as error:
        # Deliberately not echoing the value: it may contain a password.
        raise DatabaseConfigError(
            f"{DATABASE_URL_VARIABLE} is not a valid PostgreSQL connection URL."
        ) from error

    # A host starting with "/" is a Unix socket: also this computer only.
    host = str(parts.get("host", "") or "")
    is_local = host == "" or host in LOCAL_HOSTS or host.startswith("/")
    if not is_local and parts.get("sslmode") not in ENCRYPTED_SSL_MODES:
        raise DatabaseConfigError(
            f"{DATABASE_URL_VARIABLE} points to another machine without encryption. "
            "Add ?sslmode=verify-full (or at least sslmode=require) to the URL."
        )
    return url


def describe_target(url: str) -> str:
    """A printable 'database X on host:port as user' line, with no password in it."""
    parts = conninfo.conninfo_to_dict(url)
    host = parts.get("host") or "local socket"
    port = parts.get("port") or "5432"
    return f"database {parts.get('dbname', '?')!r} on {host}:{port} as {parts.get('user', '?')!r}"


def connect() -> psycopg.Connection:
    """Open a new connection to the database.

    Use it with `with`, which also ends the transaction for you:

        with connect() as connection:
            connection.execute("SELECT ...")
        # here: committed if the block finished, rolled back if it raised,
        # and the connection is closed either way.

    Raises DatabaseConfigError or DatabaseUnavailableError with a plain message.
    """
    url = get_database_url()
    try:
        return psycopg.connect(url, connect_timeout=CONNECT_TIMEOUT_SECONDS)
    except psycopg.OperationalError as error:
        # We write our own sentence instead of passing on the driver's text,
        # which can include details we don't want on screen.
        raise DatabaseUnavailableError(
            f"Could not connect to {describe_target(url)}. Is PostgreSQL running "
            "(pg_isready) and are the user and database names correct?"
        ) from error


def main() -> int:
    """Connection check: connect, ask a few facts, print them."""
    load_env_file()
    try:
        with connect() as connection:
            # execute() sends one SQL statement; fetchone() reads one result row.
            version = connection.execute("SHOW server_version").fetchone()[0]
            user, database = connection.execute("SELECT current_user, current_database()").fetchone()
            table_exists = connection.execute("SELECT to_regclass('public.expenses') IS NOT NULL").fetchone()[0]

            print(f"Connected: PostgreSQL {version}, user {user!r}, database {database!r}")
            if table_exists:
                count = connection.execute("SELECT count(*) FROM expenses").fetchone()[0]
                print(f"Table 'expenses' exists and holds {count} row(s).")
            else:
                print("Table 'expenses' does not exist yet. Create it with: "
                      "psql -U expense_app -d expenses -f db/schema.sql")
    except (DatabaseConfigError, DatabaseUnavailableError) as error:
        print(f"Database check failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
