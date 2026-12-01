"""PostgreSQL storage for expenses. Data survives a restart.

This class has exactly the same five methods as the in-memory ExpenseRepository
(create, find_all, find_by_id, update, delete), taking and returning the same
things. That sameness is the whole point of the repository layer: the service
calls these methods without knowing, or caring, which of the two it is using.

    in-memory:   self._expenses[expense.id] = expense
    PostgreSQL:  INSERT INTO expenses (...) VALUES (...)

Two rules followed in every method:
- Values are passed as parameters (%s), never glued into the SQL text, so a
  value can never be read as a command (no SQL injection).
- Each method opens one connection and one transaction: its work is saved
  completely or not at all.

Like the in-memory version, this class has no business rules and knows nothing
about MCP.
"""

import functools
import logging
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from expense_tracker.database import (
    DatabaseConfigError,
    DatabaseUnavailableError,
    connect,
    describe_target,
    get_database_url,
)
from expense_tracker.models.expense import Expense
from expense_tracker.repositories.base import StorageError
from expense_tracker.schemas.expense_schema import AddExpenseInput

logger = logging.getLogger(__name__)

# The columns we read back, in one place so every query returns the same shape.
_COLUMNS = "id, amount, category, description, payment_method, expense_date, created_at"

# The only columns update() may change. This is an allow-list: `id` and
# `created_at` are absent, so no caller can ever overwrite them, and a column
# name can only reach the SQL text if it is written here, in our own code.
_UPDATABLE_COLUMNS = ("amount", "category", "description", "payment_method", "expense_date")


def _to_expense(row: dict[str, Any]) -> Expense:
    """Turn one database row into an Expense object.

    The database's types differ slightly from the model's, so we convert:
    - id:         UUID object      -> text
    - amount:     Decimal (exact)  -> float, as the model declares
    - created_at: shown in the server's time zone -> UTC, like the in-memory version
    Building it through Expense(...) also re-validates the data on the way out.
    """
    return Expense(
        id=str(row["id"]),
        amount=float(row["amount"]),
        category=row["category"],
        description=row["description"],
        payment_method=row["payment_method"],
        expense_date=row["expense_date"],
        created_at=row["created_at"].astimezone(timezone.utc),
    )


def _to_uuid(expense_id: UUID | str) -> UUID | None:
    """Accept a UUID or its text form; None when the text is not a UUID at all."""
    try:
        return expense_id if isinstance(expense_id, UUID) else UUID(str(expense_id))
    except ValueError:
        return None


def _storage_errors(method):
    """Decorator: turn any database failure inside `method` into StorageError.

    The layers above must not depend on psycopg. They get one plain signal,
    "the storage failed". The technical detail goes to the server's log
    (stderr): the error's type and PostgreSQL's error code, but not the values
    involved, which are the user's data.
    """

    @functools.wraps(method)
    def wrapper(*args, **kwargs):
        try:
            return method(*args, **kwargs)
        except (psycopg.Error, DatabaseUnavailableError, DatabaseConfigError) as error:
            logger.error(
                "Database error in %s: %s (code %s)",
                method.__name__,
                type(error).__name__,
                getattr(error, "sqlstate", None),
            )
            raise StorageError("The expense database could not complete the request.") from error

    return wrapper


class PostgresExpenseRepository:
    # Data lives in the database, so it survives a restart.
    persistent = True

    def describe(self) -> str:
        return f"PostgreSQL ({describe_target(get_database_url())})"

    def check_ready(self) -> None:
        """Startup check: can we connect, and is the table there?

        Raises DatabaseConfigError / DatabaseUnavailableError with a message
        that says what to fix.
        """
        with self._open_connection() as connection:
            exists = connection.execute("SELECT to_regclass('public.expenses') IS NOT NULL").fetchone()[0]
        if not exists:
            raise DatabaseUnavailableError(
                "Connected, but the table 'expenses' does not exist. Create it with: "
                "psql -U expense_app -d expenses -f db/schema.sql"
            )

    def __init__(self, open_connection: Callable[[], psycopg.Connection] = connect) -> None:
        # How to get a connection. Passed in so a test can supply its own; by
        # default it is database.connect(), which reads EXPENSE_DATABASE_URL.
        self._open_connection = open_connection

    @_storage_errors
    def create(self, data: AddExpenseInput) -> Expense:
        # `with` commits when the block ends normally, rolls back if it raises,
        # and closes the connection either way.
        with self._open_connection() as connection:
            # dict_row: get each row as {"column": value} instead of a tuple.
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    # RETURNING hands back the row exactly as stored (e.g. with
                    # the amount rounded), so what we return is what is saved.
                    f"""
                    INSERT INTO expenses ({_COLUMNS})
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING {_COLUMNS}
                    """,
                    (
                        uuid4(),  # the id is generated here, as before
                        data.amount,
                        data.category.value,  # enum -> its text ("FOOD")
                        data.description,
                        data.payment_method.value,
                        data.expense_date,
                        datetime.now(timezone.utc),  # always UTC, time-zone aware
                    ),
                )
                return _to_expense(cursor.fetchone())

    @_storage_errors
    def find_all(self) -> list[Expense]:
        with self._open_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                # Oldest first, like the in-memory dict's insertion order. `id`
                # breaks ties so the order is always the same.
                cursor.execute(f"SELECT {_COLUMNS} FROM expenses ORDER BY created_at, id")
                return [_to_expense(row) for row in cursor.fetchall()]

    @_storage_errors
    def find_by_id(self, expense_id: UUID | str) -> Expense | None:
        uuid = _to_uuid(expense_id)
        if uuid is None:
            return None  # not even a valid id, so it cannot exist
        with self._open_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(f"SELECT {_COLUMNS} FROM expenses WHERE id = %s", (uuid,))
                row = cursor.fetchone()  # None when no row matched
                return _to_expense(row) if row else None

    @_storage_errors
    def update(self, expense_id: UUID | str, changes: dict[str, Any]) -> Expense | None:
        uuid = _to_uuid(expense_id)
        if uuid is None:
            return None

        # Keep only columns from the allow-list; anything else is ignored.
        safe_changes = {k: v for k, v in changes.items() if k in _UPDATABLE_COLUMNS}
        if not safe_changes:
            return self.find_by_id(uuid)  # nothing to change

        # Build "amount = %s, description = %s" for just the columns given.
        # The column names come from our allow-list and are quoted by
        # sql.Identifier; the values still travel separately as parameters.
        assignments = sql.SQL(", ").join(
            sql.SQL("{} = %s").format(sql.Identifier(column)) for column in safe_changes
        )
        query = sql.SQL("UPDATE expenses SET {} WHERE id = %s RETURNING {}").format(
            assignments, sql.SQL(_COLUMNS)
        )
        # Enums are stored as their text; everything else goes in as it is.
        values = [getattr(value, "value", value) for value in safe_changes.values()]

        with self._open_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(query, (*values, uuid))
                row = cursor.fetchone()  # None when the id does not exist
                return _to_expense(row) if row else None

    @_storage_errors
    def delete(self, expense_id: UUID | str) -> bool:
        uuid = _to_uuid(expense_id)
        if uuid is None:
            return False
        with self._open_connection() as connection:
            cursor = connection.execute("DELETE FROM expenses WHERE id = %s", (uuid,))
            # rowcount = how many rows the statement removed: 1 if it existed, else 0.
            return cursor.rowcount == 1
