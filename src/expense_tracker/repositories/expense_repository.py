"""In-memory storage for expenses. Data is lost on restart.

The repository only stores and retrieves. It has no business rules (those are in
the service) and knows nothing about MCP. When we move to PostgreSQL, only this
file changes: same methods, SQL inside.
"""

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from expense_tracker.models.expense import Expense
from expense_tracker.schemas.expense_schema import AddExpenseInput

# Fields the repository owns. Callers can never set or change them.
_PROTECTED_FIELDS = {"id", "created_at"}


class ExpenseRepository:
    # Data lives in this process's memory, so it does not survive a restart.
    persistent = False

    def describe(self) -> str:
        return "in memory (expenses are lost when the server stops)"

    def __init__(self) -> None:
        # id -> Expense. A dict gives fast lookup by id and keeps insertion order.
        self._expenses: dict[str, Expense] = {}

    def create(self, data: AddExpenseInput) -> Expense:
        expense = Expense(
            id=str(uuid4()),
            created_at=datetime.now(timezone.utc),  # always UTC, time-zone aware
            **data.model_dump(),
        )
        self._expenses[expense.id] = expense
        return expense

    def find_all(self) -> list[Expense]:
        # A new list, so callers can't add/remove items in our storage.
        return list(self._expenses.values())

    def find_by_id(self, expense_id: UUID | str) -> Expense | None:
        return self._expenses.get(str(expense_id))

    def update(self, expense_id: UUID | str, changes: dict[str, Any]) -> Expense | None:
        current = self.find_by_id(expense_id)
        if current is None:
            return None

        safe_changes = {k: v for k, v in changes.items() if k not in _PROTECTED_FIELDS}
        # Build a new Expense and re-validate it (model_validate), so bad data
        # can't slip into storage even if a caller skips the input schema.
        updated = Expense.model_validate({**current.model_dump(), **safe_changes})
        self._expenses[updated.id] = updated
        return updated

    def delete(self, expense_id: UUID | str) -> bool:
        return self._expenses.pop(str(expense_id), None) is not None

