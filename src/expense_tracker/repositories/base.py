"""What every expense storage must offer, and how one is chosen at startup.

There are two storages: in memory (ExpenseRepository) and PostgreSQL
(PostgresExpenseRepository). The service uses whichever it is given, through
the methods listed in ExpenseStore below, and never needs to know which.

Which one is used is decided by a setting, not by editing code:

    EXPENSE_DATABASE_URL is set      -> PostgreSQL (expenses are kept)
    EXPENSE_DATABASE_URL is not set  -> memory     (expenses are lost on restart)
"""

import os
from typing import Any, Protocol
from uuid import UUID

from expense_tracker.models.expense import Expense
from expense_tracker.schemas.expense_schema import AddExpenseInput


class StorageError(Exception):
    """The storage failed for a technical reason (e.g. the database is down).

    Raised by a repository instead of its own low-level error, so the layers
    above can react to "storage failed" without knowing which storage it is.
    """


class ExpenseStore(Protocol):
    """The methods a storage must have. A Protocol is a checklist, not a parent
    class: any class with these methods fits, without having to inherit anything."""

    # True when data survives a restart of the server.
    persistent: bool

    def describe(self) -> str:
        """One line for the startup log, saying where the data lives."""
        ...

    def create(self, data: AddExpenseInput) -> Expense: ...

    def find_all(self) -> list[Expense]: ...

    def find_by_id(self, expense_id: UUID | str) -> Expense | None: ...

    def update(self, expense_id: UUID | str, changes: dict[str, Any]) -> Expense | None: ...

    def delete(self, expense_id: UUID | str) -> bool: ...


def create_expense_store() -> ExpenseStore:
    """Build the storage chosen by the settings. Called once, at server startup.

    For PostgreSQL this also checks, right now, that the database can be
    reached and the table exists. Better to refuse to start with a clear
    message than to start and fail on the first request.
    """
    # Imported here, not at the top: these modules import this one for
    # StorageError, and the PostgreSQL driver is only loaded when it is needed.
    from expense_tracker.database import DATABASE_URL_VARIABLE

    if os.environ.get(DATABASE_URL_VARIABLE, "").strip():
        from expense_tracker.repositories.postgres_expense_repository import (
            PostgresExpenseRepository,
        )

        store = PostgresExpenseRepository()
        store.check_ready()
        return store

    from expense_tracker.repositories.expense_repository import ExpenseRepository

    return ExpenseRepository()
