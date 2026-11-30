"""MCP tool: get_expenses. Takes no arguments and returns every recorded expense.

Like every tool, it is a thin adapter: it asks the service for the data and
lets the SDK turn the result into an MCP response. No business or storage
logic here.
"""

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations  # behaviour hints shown to clients
from pydantic import BaseModel

from expense_tracker.models.expense import Expense
from expense_tracker.services.expense_service import expense_service


class ExpenseList(BaseModel):
    """The tool's response: one JSON object wrapping the list.

    Why not return list[Expense] directly? The SDK would then send each expense
    as a separate text block, and an empty list as *no* text at all, so a
    client reading only the text would see nothing. One object gives exactly
    one text block every time, e.g. {"expenses": [], "count": 0}.
    """

    expenses: list[Expense]  # oldest first
    count: int  # number of expenses, handy for clients and LLMs


def register_get_expenses_tool(server: MCPServer) -> None:
    """Register the get_expenses tool on the given server.

    Called once at startup by server/mcp_server.py.
    """

    # Registers the function below as an MCP tool (it doesn't run it). With no
    # parameters, the tool's input schema is an empty object: clients call it
    # with {} as the arguments.
    @server.tool(
        # The name clients use in tools/call.
        name="get_expenses",
        # What an LLM reads to decide when to call this tool.
        description=(
            "List all recorded expenses, oldest first. "
            "Returns an empty list when there are none."
        ),
        # Hints only, not enforced by the SDK. This tool is the safest kind:
        # it never changes anything, so clients may call it freely and retry it.
        annotations=ToolAnnotations(
            title="Get expenses",  # human-friendly name for UIs
            read_only_hint=True,  # only reads, never changes data
            destructive_hint=False,  # nothing is overwritten or deleted
            idempotent_hint=True,  # calling it again gives the same answer (if nothing else changed)
            open_world_hint=False,  # talks only to our own storage
        ),
    )
    def get_expenses() -> ExpenseList:  # return type -> the tool's output schema
        """Runs when a client calls tools/call with name "get_expenses"."""

        # The service returns a copy of the stored list, in the order the
        # expenses were added. Nothing here can fail in a way the user should
        # see, so there is no ToolError handling: an unexpected crash would
        # still be caught by the SDK and reported as a generic tool error.
        expenses = expense_service.get_expenses()

        # The SDK converts this into the MCP result: one JSON text block in
        # `content` plus the same data in `structuredContent`.
        return ExpenseList(expenses=expenses, count=len(expenses))
