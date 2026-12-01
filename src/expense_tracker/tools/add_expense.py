"""MCP tool: add_expense. Validates input, calls the service, formats the result.

A tool is a thin adapter between MCP and the service:
1. The SDK validates the arguments against the parameter types below (the same
   types produce the JSON Schema clients see in tools/list).
2. We hand them to the service, which applies the business rules.
3. We return the created Expense; the SDK turns it into the MCP result.

No business or storage logic here.
"""

from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError  # an "expected" tool failure
from mcp.types import ToolAnnotations  # behaviour hints shown to clients
from pydantic import Field

from expense_tracker.models.expense import Category, Expense, PaymentMethod
from expense_tracker.schemas.expense_schema import (
    AddExpenseInput,
    Amount,
    Description,
    ExpenseDate,
)
from expense_tracker.services.expense_service import ExpenseError, expense_service


def register_add_expense_tool(server: MCPServer) -> None:
    """Register the add_expense tool on the given server.

    Called once at startup by server/mcp_server.py. Taking the server as an
    argument keeps this file independent of how the server is created.
    """

    # The decorator registers the function below as an MCP tool. It does NOT run
    # it: it records the name, description and annotations, and reads the
    # parameter and return types to build the input/output JSON Schemas that
    # clients receive from tools/list.
    @server.tool(
        # The name clients use in tools/call.
        name="add_expense",
        # What an LLM reads to decide when and how to call this tool, so it
        # states the rules a caller must follow.
        description=(
            "Record a new expense. Dates use DD-MM-YYYY and can't be in the future. "
            "The description is optional. "
            "Returns the created expense, including its generated id."
        ),
        # Hints only: they describe the tool's behaviour to clients but are not
        # enforced by the SDK.
        annotations=ToolAnnotations(
            title="Add expense",  # human-friendly name for UIs
            read_only_hint=False,  # it changes data
            destructive_hint=False,  # it only adds, never overwrites or deletes
            idempotent_hint=False,  # calling it twice creates two expenses
            open_world_hint=False,  # talks only to our own storage
        ),
    )
    def add_expense(
        # Each parameter becomes one tool argument. Its type carries the rules
        # (from schemas/expense_schema.py), which the SDK checks before this
        # function runs, so invalid input never reaches the code below.
        amount: Amount,  # number > 0
        category: Annotated[Category, Field(description="Expense category")],  # one of the 5 categories
        payment_method: Annotated[PaymentMethod, Field(description="How it was paid")],  # UPI / CASH / CARD
        expense_date: ExpenseDate,  # real date in DD-MM-YYYY
        # The only optional argument. It has a default (""), which is what makes
        # the SDK leave it out of the schema's "required" list. Python wants
        # parameters with defaults last, hence its place at the end.
        description: Description = "",  # up to 200 characters, spaces trimmed
    ) -> Expense:  # return type -> the tool's output schema
        """Runs when a client calls tools/call with name "add_expense"."""

        # Bundle the validated arguments into the input model the service expects.
        data = AddExpenseInput(
            amount=amount,
            category=category,
            description=description,
            payment_method=payment_method,
            expense_date=expense_date,
        )

        try:
            # Business rules (e.g. no future dates) and storage happen in the
            # service. The SDK converts the returned Expense into the MCP result:
            # JSON text in `content` plus the same data in `structuredContent`.
            return expense_service.add_expense(data)
        except ExpenseError as error:
            # An expected refusal (e.g. future date). Re-raising it as ToolError
            # makes the SDK return is_error=True with our message to the client.
            # Any other exception is treated as a crash: the client only sees
            # "Error executing tool add_expense" and the server keeps running.
            raise ToolError(str(error)) from error
