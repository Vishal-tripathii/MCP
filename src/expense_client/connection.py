"""How the client reaches the expense MCP server.

With stdio there is no address to connect to. The client *starts* the server as
a child process and talks to it through that process's stdin/stdout. So
"connecting" means: know the command that starts the server, run it, and do the
MCP handshake. This is exactly what MCP Inspector did for us in Phase 1.
"""

import os
import sys

import mcp
from mcp.client.stdio import StdioServerParameters

# Environment variables the server is allowed to receive from us. The SDK does
# NOT hand our whole environment to the child process: by default the server
# gets only a few basics (HOME, PATH, ...). Anything else must be listed here.
# This is a safety feature: secrets in our environment (such as an LLM API
# token) are never passed to the server, which has no use for them.
# EXPENSE_DATABASE_URL is the one setting here that can hold a password. The
# server is the program that needs it, so it is passed on; the LLM never sees it.
SERVER_ENV_VARS = ("EXPENSE_TIMEZONE", "EXPENSE_DATABASE_URL", "EXPENSE_ENV_FILE")


def expense_server_parameters() -> StdioServerParameters:
    """Describe how to launch the expense server: which command, which arguments.

    Nothing is started here. This only builds the "recipe" the client follows
    when it connects.
    """

    # Pass on only the allow-listed variables, and only those that are set.
    env = {name: os.environ[name] for name in SERVER_ENV_VARS if name in os.environ}

    return StdioServerParameters(
        # sys.executable is the Python running this client (the one in .venv).
        # Using it means the server starts with the same interpreter and the same
        # installed packages, on any machine, with no hard-coded path.
        command=sys.executable,
        # Same as typing `python -m expense_tracker` in a terminal (Step 1.14).
        args=["-m", "expense_tracker"],
        env=env,
    )


def connect_to_expense_server() -> mcp.Client:
    """Return a client for the expense server. Use it with `async with`.

        async with connect_to_expense_server() as client:
            tools = await client.list_tools()

    Entering the `async with` block starts the server process and performs the
    MCP handshake (initialize). Leaving it closes the server's stdin, which
    makes the server stop. So the server lives exactly as long as the block.
    """
    return mcp.Client(expense_server_parameters())
