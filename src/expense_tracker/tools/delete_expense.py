"""MCP tool: delete_expense. Permanently removes one expense by id.

Like every tool, it is a thin adapter: arguments in -> service -> MCP result out.
No business or storage logic here.

Safety note: deleting is irreversible. The server can only *describe* that with
destructive_hint=True; it is the MCP client's (host app's) job to ask the user
before calling a destructive tool. In a real finance app, deletion would also
need proper user authorization, not just a valid id.
"""

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError  # an "expected" tool failure
from mcp.types import ToolAnnotations  # behaviour hints shown to clients
from pydantic import BaseModel

from expense_tracker.schemas.expense_schema import ExpenseId
from expense_tracker.services.expense_service import ExpenseError, expense_service


class DeleteResult(BaseModel):
    """The tool's response: a confirmation saying which expense was removed.

    Returning a small object (rather than plain text) gives clients the same
    structured result shape as the other tools.
    """

    deleted: bool  # always True on success; failures come back as tool errors
    id: str  # the id that was deleted, so the caller can confirm it was the right one


def register_delete_expense_tool(server: MCPServer) -> None:
    """Register the delete_expense tool on the given server.

    Called once at startup by server/mcp_server.py.
    """

    # Registers the function below as an MCP tool (it doesn't run it) and
    # builds the input/output JSON Schemas from its parameter and return types.
    @server.tool(
        # The name clients use in tools/call.
        name="delete_expense",
        # What an LLM reads to decide when to call this tool. It states plainly
        # that the action is permanent.
        description=(
            "Permanently delete an expense by id. This cannot be undone. "
            "Returns a confirmation with the deleted id."
        ),
        # Hints only, not enforced by the SDK. destructive_hint=True is the
        # signal a client uses to ask the user for confirmation first.
        annotations=ToolAnnotations(
            title="Delete expense",  # human-friendly name for UIs
            read_only_hint=False,  # it changes data
            destructive_hint=True,  # the expense is gone for good
            # Repeating the call has no further effect on the data: the expense
            # is already gone (the second call just reports "not found").
            idempotent_hint=True,
            open_world_hint=False,  # talks only to our own storage
        ),
    )
    def delete_expense(
        # Which expense to delete. The SDK rejects anything that isn't a valid
        # UUID before this function runs.
        id: ExpenseId,
    ) -> DeleteResult:  # return type -> the tool's output schema
        """Runs when a client calls tools/call with name "delete_expense"."""

        try:
            # The service raises ExpenseNotFoundError if the id doesn't exist.
            expense_service.delete_expense(id)
        except ExpenseError as error:
            # Expected refusal: "Expense not found: <id>".
            # ToolError makes the SDK return is_error=True with our message.
            raise ToolError(str(error)) from error

        # Only reached if the delete succeeded.
        return DeleteResult(deleted=True, id=str(id))
