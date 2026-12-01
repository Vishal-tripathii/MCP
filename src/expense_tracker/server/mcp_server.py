"""Creates the MCPServer and registers all tools.

This file is the "composition root" of the MCP layer: the one place that says
which capabilities this server exposes. It answers two questions a client asks
when it connects:

1. initialize  -> "Who are you?"        name, version, instructions (set here)
2. tools/list  -> "What can you do?"    the four tools (registered here)

It knows nothing about business rules or storage. Those live in the service and
the repository, which the tools reach on their own.
"""

from mcp.server.mcpserver import MCPServer

from expense_tracker.services.expense_service import expense_service
from expense_tracker.tools.add_expense import register_add_expense_tool
from expense_tracker.tools.delete_expense import register_delete_expense_tool
from expense_tracker.tools.get_expenses import register_get_expenses_tool
from expense_tracker.tools.update_expense import register_update_expense_tool

# Identity the server reports in the initialize response. Constants so the
# entry point (Step 1.14) and tests can refer to the same values.
SERVER_NAME = "expense-mcp-server"
SERVER_VERSION = "1.0.0"

# A short guide the server sends to every client during initialize. A host app
# usually places it in the LLM's context, so it covers what an LLM needs to use
# the tools well *as a group*. Rules for one tool belong in that tool's
# description; this text is for what spans several tools.
SERVER_INSTRUCTIONS = (
    "Expense tracker: record, list, update and delete personal expenses.\n"
    "- Dates are DD-MM-YYYY (e.g. 29-11-2026) and can't be in the future.\n"
    "- Every expense has an id. Call get_expenses to find the id before calling "
    "update_expense or delete_expense; never guess an id.\n"
    "- delete_expense is permanent. Confirm with the user before calling it."
)
# Added only when the storage is in memory, so the text is always true.
IN_MEMORY_NOTE = "\n- Data is kept in memory only and is lost when the server restarts."


def create_expense_mcp_server() -> MCPServer:
    """Build the expense MCP server with all four tools registered.

    A function (instead of a module-level `server = MCPServer(...)`) so that
    importing this file has no side effects and every caller gets a fresh
    server: the entry point creates one to run, a test creates its own.

    Note: a fresh server is not a fresh data store. All servers created in one
    process share the single `expense_service` instance the tools import.

    This only *builds* the server. It does not start it: choosing the
    transport (stdio) and running is the entry point's job (Step 1.14).
    """

    # Creating the server opens no connection and starts nothing. It is an
    # object that holds the identity below plus a (so far empty) tool registry.
    server = MCPServer(
        name=SERVER_NAME,
        version=SERVER_VERSION,
        instructions=SERVER_INSTRUCTIONS
        + ("" if expense_service.storage_is_persistent else IN_MEMORY_NOTE),
    )

    # Each register function attaches one tool to the server (see the
    # @server.tool decorator inside each tools/*.py file). After these four
    # calls, tools/list returns exactly these four tools, in this order.
    register_add_expense_tool(server)
    register_get_expenses_tool(server)
    register_update_expense_tool(server)
    register_delete_expense_tool(server)

    return server
