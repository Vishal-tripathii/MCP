"""MCP tool: update_expense. Changes one or more fields of an existing expense.

Like every tool, it is a thin adapter: arguments in -> service -> MCP result out.
No business or storage logic here.
"""

from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError  # an "expected" tool failure
from mcp.types import ToolAnnotations  # behaviour hints shown to clients
from pydantic import Field, ValidationError

from expense_tracker.models.expense import Category, Expense, PaymentMethod
from expense_tracker.schemas.expense_schema import (
    Amount,
    Description,
    ExpenseDate,
    ExpenseId,
    UpdateExpenseInput,
)
from expense_tracker.services.expense_service import ExpenseError, expense_service


def register_update_expense_tool(server: MCPServer) -> None:
    """Register the update_expense tool on the given server.

    Called once at startup by server/mcp_server.py.
    """

    # Registers the function below as an MCP tool (it doesn't run it) and
    # builds the input/output JSON Schemas from its parameter and return types.
    @server.tool(
        # The name clients use in tools/call.
        name="update_expense",
        # What an LLM reads to decide when and how to call this tool. It says
        # that only the given fields change, so callers don't resend everything.
        description=(
            "Update an existing expense by id. Send only the fields to change "
            "(at least one); the others keep their current values. Dates use "
            "DD-MM-YYYY and can't be in the future. Returns the updated expense."
        ),
        # Hints only, not enforced by the SDK.
        annotations=ToolAnnotations(
            title="Update expense",  # human-friendly name for UIs
            read_only_hint=False,  # it changes data
            destructive_hint=True,  # old values are overwritten and can't be recovered
            idempotent_hint=True,  # sending the same update twice gives the same result
            open_world_hint=False,  # talks only to our own storage
        ),
    )
    def update_expense(
        # Required: which expense to change. The SDK rejects anything that
        # isn't a valid UUID before this function runs.
        id: ExpenseId,
        # Optional: each field defaults to None, meaning "leave it unchanged".
        # When a value IS given, the same rules as add_expense apply.
        amount: Amount | None = None,  # number > 0
        category: Annotated[Category | None, Field(description="New category")] = None,
        description: Description | None = None,  # up to 200 characters; "" clears it
        payment_method: Annotated[PaymentMethod | None, Field(description="New payment method")] = None,
        expense_date: ExpenseDate | None = None,  # real date in DD-MM-YYYY
    ) -> Expense:  # return type -> the tool's output schema
        """Runs when a client calls tools/call with name "update_expense"."""

        try:
            # Bundle the optional fields into the update model. Its validator
            # rejects a call that changes nothing (every field left out).
            changes = UpdateExpenseInput(
                amount=amount,
                category=category,
                description=description,
                payment_method=payment_method,
                expense_date=expense_date,
            )
        except ValidationError as error:
            # This check runs inside our function, after the SDK's own
            # argument validation, so we must report it ourselves. Without
            # this, the SDK would treat it as a crash and the client would only
            # see a generic error.
            raise ToolError("Provide at least one field to update") from error

        try:
            # The service checks the new date (if any) and that the id exists,
            # then the repository stores a new, re-validated copy. `id` and
            # `created_at` are never changed.
            return expense_service.update_expense(id, changes)
        except ExpenseError as error:
            # Expected refusals: "Expense not found: <id>" or a future date.
            # ToolError makes the SDK return is_error=True with our message.
            raise ToolError(str(error)) from error
