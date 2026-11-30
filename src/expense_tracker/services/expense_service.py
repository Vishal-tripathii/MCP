"""Business logic for expenses. Knows nothing about MCP.

Sits between the tools and the repository:
- tools:      "the client asked to add this expense"
- service:    "is that allowed?"  (rules that depend on context, like today's date)
- repository: "store it"

Errors are raised as ExpenseError subclasses with a user-readable message. The
tools turn them into MCP error results.
"""

import os
from collections.abc import Callable
from datetime import date, datetime, timezone
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from expense_tracker.models.expense import DATE_FORMAT, Expense
from expense_tracker.repositories.expense_repository import (
    ExpenseRepository,
    expense_repository,
)
from expense_tracker.schemas.expense_schema import AddExpenseInput, UpdateExpenseInput

# The user's time zone, used to decide what "today" is. Override with the
# EXPENSE_TIMEZONE environment variable, e.g. EXPENSE_TIMEZONE=Europe/London
DEFAULT_TIMEZONE = "Asia/Kolkata"


# ---- Errors -------------------------------------------------------------------


class ExpenseError(Exception):
    """Base class: a request we refuse, with a message safe to show the user."""


class ExpenseNotFoundError(ExpenseError):
    def __init__(self, expense_id: UUID | str) -> None:
        super().__init__(f"Expense not found: {expense_id}")


class FutureExpenseDateError(ExpenseError):
    def __init__(self, expense_date: date, today: date) -> None:
        super().__init__(
            f"Expense date {expense_date.strftime(DATE_FORMAT)} is in the future "
            f"(today is {today.strftime(DATE_FORMAT)})"
        )


# ---- Service ------------------------------------------------------------------


def _load_timezone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise ValueError(f"Unknown time zone {name!r} (set EXPENSE_TIMEZONE correctly)") from error


class ExpenseService:
    def __init__(
        self,
        repository: ExpenseRepository,
        timezone_name: str = DEFAULT_TIMEZONE,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self._repository = repository
        self._timezone = _load_timezone(timezone_name)
        # The clock is a parameter so tests can pretend it's any time of day.
        self._clock = clock

    def today(self) -> date:
        """Today's date in the user's time zone, not UTC or the server's clock."""
        return self._clock().astimezone(self._timezone).date()

    def _reject_future_date(self, expense_date: date) -> None:
        today = self.today()
        if expense_date > today:
            raise FutureExpenseDateError(expense_date, today)

    # ---- Operations used by the tools ----

    def add_expense(self, data: AddExpenseInput) -> Expense:
        self._reject_future_date(data.expense_date)
        return self._repository.create(data)

    def get_expenses(self) -> list[Expense]:
        return self._repository.find_all()

    def update_expense(self, expense_id: UUID | str, data: UpdateExpenseInput) -> Expense:
        changes = data.changes()
        if "expense_date" in changes:
            self._reject_future_date(changes["expense_date"])

        updated = self._repository.update(expense_id, changes)
        if updated is None:
            raise ExpenseNotFoundError(expense_id)
        return updated

    def delete_expense(self, expense_id: UUID | str) -> None:
        if not self._repository.delete(expense_id):
            raise ExpenseNotFoundError(expense_id)


# One shared instance for the whole server process.
expense_service = ExpenseService(
    expense_repository,
    timezone_name=os.environ.get("EXPENSE_TIMEZONE", DEFAULT_TIMEZONE),
)
