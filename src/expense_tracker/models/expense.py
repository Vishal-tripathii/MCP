"""Expense data model and enums (category, payment method).

This describes what a *stored* expense looks like. It is shared by every layer
(repository, service, tools). Validation of *incoming tool arguments* lives in
schemas/expense_schema.py.
"""

from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict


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
    description: str
    payment_method: PaymentMethod
    expense_date: date
    created_at: datetime
