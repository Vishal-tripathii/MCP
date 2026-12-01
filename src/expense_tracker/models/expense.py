"""Expense data model and enums (category, payment method).

This describes what a *stored* expense looks like. It is shared by every layer
(repository, service, tools). Validation of *incoming tool arguments* lives in
schemas/expense_schema.py.
"""

from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, PlainSerializer, WithJsonSchema

DATE_FORMAT = "%d-%m-%Y"  # DD-MM-YYYY, e.g. 29-11-2026


def _parse_ddmmyyyy(value: Any) -> date:
    """Accept a date object, or a string in DD-MM-YYYY. Reject anything else."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return datetime.strptime(value.strip(), DATE_FORMAT).date()
        except ValueError:
            pass
    raise ValueError("Date must be a real date in DD-MM-YYYY format, e.g. 29-11-2026")


# A real `date` inside Python, but read and written as "DD-MM-YYYY" text.
DayMonthYearDate = Annotated[
    date,
    BeforeValidator(_parse_ddmmyyyy),  # input:  "29-11-2026" -> date(2026, 11, 29)
    # output: back to text, only when producing JSON (inside Python it stays a date)
    PlainSerializer(lambda d: d.strftime(DATE_FORMAT), return_type=str, when_used="json"),
    WithJsonSchema({"type": "string", "pattern": r"^\d{2}-\d{2}-\d{4}$", "examples": ["29-11-2026"]}),
]


class Category(StrEnum):
    FOOD = "FOOD"
    TRAVEL = "TRAVEL"
    SHOPPING = "SHOPPING"
    BILLS = "BILLS"
    OTHER = "OTHER"


class PaymentMethod(StrEnum):
    UPI = "UPI"
    CASH = "CASH"
    CARD = "CARD"


class Expense(BaseModel):
    # frozen: an Expense can't be changed in place. Updates create a new copy,
    # so nothing can accidentally overwrite `id` or `created_at`.
    model_config = ConfigDict(frozen=True)

    id: str
    amount: float
    category: Category
    description: str = ""  # optional; "" means no description was given
    payment_method: PaymentMethod
    expense_date: DayMonthYearDate
    created_at: datetime
