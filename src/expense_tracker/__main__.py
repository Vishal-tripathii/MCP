"""Entry point: starts the MCP server over stdio. Run with: python -m expense_tracker

Python runs this file when the package is started with `-m`. Its only job is to
turn the server object from server/mcp_server.py into a running process.

stdio transport in one picture:

    MCP client (Inspector, later our own client)
        │  starts this program as a child process, then
        │  writes requests to our stdin ──► we read JSON-RPC messages
        ◄── we write JSON-RPC replies to our stdout
        (our stderr is free: logs and diagnostics go there)

THE RULE: never print to stdout in a stdio server. stdout is the protocol
channel, so a stray print() lands in the middle of the JSON-RPC stream and the
client fails to parse it. Everything meant for a human goes to stderr.
"""

import sys


def log(message: str) -> None:
    """Write one diagnostic line to stderr (never stdout, see the rule above)."""
    print(f"[expense-mcp-server] {message}", file=sys.stderr, flush=True)


def main() -> int:
    """Create the server, run it over stdio and return the process exit code.

    Returns 0 after a normal stop and 1 when the server could not start. The
    caller passes that number to sys.exit(), so whoever launched us (a client,
    a shell script) can tell success from failure.
    """

    # --- 1. Build the server -------------------------------------------------
    # The import sits inside the function on purpose. Importing the server
    # module loads the service, which reads EXPENSE_TIMEZONE right away; a bad
    # value raises ValueError *during the import*. Importing here lets us catch
    # that and explain it, instead of dying with a traceback at the top of the file.
    # The same happens with the storage: when a database is configured, loading
    # the service connects to it at once, and fails here if it can't.
    from expense_tracker.database import (
        DatabaseConfigError,
        DatabaseUnavailableError,
        load_env_file,
    )

    # First of all, pick up settings saved in the project's .env file (such as
    # the database address), so they apply whichever terminal started us. This
    # must run before the imports below, because those read the settings.
    load_env_file()

    try:
        from expense_tracker.server.mcp_server import (
            SERVER_NAME,
            SERVER_VERSION,
            create_expense_mcp_server,
        )
        from expense_tracker.services.expense_service import expense_service

        server = create_expense_mcp_server()
    except (ValueError, DatabaseConfigError, DatabaseUnavailableError) as error:
        # A configuration mistake the user can fix: say what is wrong and stop.
        # Any other exception is a bug, so we let Python print its traceback
        # (to stderr) and exit non-zero on its own.
        log(f"Could not start: {error}")
        return 1

    # --- 2. Run it -----------------------------------------------------------
    log(f"{SERVER_NAME} {SERVER_VERSION} running on stdio. Waiting for a client (Ctrl+C to stop).")
    log(f"Storage: {expense_service.describe_storage()}")
    try:
        # Blocks here for the whole life of the server: it reads requests from
        # stdin, runs the matching tool and writes replies to stdout. "stdio" is
        # the default; naming it makes the choice visible. It returns when the
        # client closes our stdin (i.e. disconnects).
        server.run(transport="stdio")
    except KeyboardInterrupt:
        # Ctrl+C in a terminal. A normal way to stop, not an error.
        log("Stopped by Ctrl+C.")
        return 0

    log("Client disconnected. Stopped.")
    return 0


# True for `python -m expense_tracker`, False when another file imports this
# module. That way importing it (e.g. from a test) never starts a server.
if __name__ == "__main__":
    sys.exit(main())
