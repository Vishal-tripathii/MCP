"""Pydantic input schemas for tool arguments (add / update).

Tool arguments come from an MCP client, often written by an LLM, so they can be
malformed. Everything here is checked at runtime before any business logic runs.

Two kinds of definitions:
- Field types (Amount, Description, ...): reusable rules for a single argument.
  Tools use them as parameter types, so the rules also appear in the JSON Schema
  that clients see in tools/list.
- Input models (AddExpenseInput, UpdateExpenseInput): a whole set of arguments,
  passed from the tools to the service.
"""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from expense_tracker.models.expense import Category, DayMonthYearDate, PaymentMethod

# ---- Field types --------------------------------------------------------------

Amount = Annotated[
    float,
    Field(gt=0, description="Amount spent; must be greater than 0"),
]

# Optional: an expense can be saved without saying what it was for. There is
# no min_length, so "" (empty) is allowed and means "no description".
Description = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=200),
    Field(description="Optional. What the expense was for, e.g. 'Dinner'. Leave out if unknown."),
]

ExpenseDate = Annotated[
    DayMonthYearDate,
    Field(description="Date of the expense in DD-MM-YYYY format, e.g. 29-11-2026"),
]

ExpenseId = Annotated[
    UUID,
    Field(description="ID of an existing expense (UUID)"),
]

# ---- Input models -------------------------------------------------------------


class AddExpenseInput(BaseModel):
    """The fields needed to create an expense. Only `description` may be left out."""

    model_config = ConfigDict(extra="forbid")

    amount: Amount
    category: Category
    description: Description = ""  # optional; empty when not given
    payment_method: PaymentMethod
    expense_date: ExpenseDate


class UpdateExpenseInput(BaseModel):
    """Every field optional; only the fields provided are changed.

    `id` and `created_at` are deliberately absent, so they can never be updated.
    """

    model_config = ConfigDict(extra="forbid")

    amount: Amount | None = None
    category: Category | None = None
    description: Description | None = None
    payment_method: PaymentMethod | None = None
    expense_date: ExpenseDate | None = None

    @model_validator(mode="after")
    def at_least_one_field(self) -> "UpdateExpenseInput":
        if not self.model_dump(exclude_none=True):
            raise ValueError("Provide at least one field to update")
        return self

    def changes(self) -> dict:
        """Only the fields the caller actually provided."""
        return self.model_dump(exclude_none=True)
