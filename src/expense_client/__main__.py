"""The expense chat. Run with: python -m expense_client        (add --trace to see the tool calls)

(The local model must be running in another terminal: python -m expense_client.local_model)

One chat session = one server process + one conversation, kept open for as long
as you keep typing. That is what the one-shot demos lacked:
- the server keeps its expenses between your messages (until you leave; storage
  is still in memory),
- the LLM is shown the earlier messages each time, so "delete that one" or a
  one-word answer like "cash" makes sense.

Type a sentence and press Enter. Leave with: exit, quit, Ctrl+D or Ctrl+C.
"""

import json
import sys

import anyio
from mcp.shared.exceptions import MCPError

from expense_client.agent import ExpenseAgent
from expense_client.connection import connect_to_expense_server
from expense_client.grounding import ExpenseGrounding
from expense_client.llm import LLMError, create_llm_client
from expense_client.prompts import build_system_message
from expense_client.settings import LLMSettings, SettingsError, load_llm_settings

EXIT_WORDS = {"exit", "quit", "bye"}
MAX_MESSAGE_LENGTH = 2000


async def ask_user_to_approve(tool_name: str, arguments: dict) -> bool:
    """Ask the human, on the terminal, whether a risky tool may run.

    Only an explicit "y" allows it. Anything else, or no terminal to ask on
    (e.g. the program is run by a script), means no.
    """
    if not sys.stdin.isatty():
        print("  (no terminal to ask for permission, so the answer is no)")
        return False
    question = f"  Allow {tool_name} {json.dumps(arguments, ensure_ascii=False)}? [y/N] "
    answer = await anyio.to_thread.run_sync(lambda: input(question))
    return answer.strip().lower() == "y"


async def read_line(prompt: str) -> str | None:
    """Wait for the user to type a line. Returns None when they close the input (Ctrl+D)."""
    try:
        # input() blocks, so it runs in a worker thread; the connection to the
        # MCP server stays alive while we wait for the user.
        return await anyio.to_thread.run_sync(lambda: input(prompt))
    except EOFError:
        return None


async def chat_session(settings: LLMSettings, show_trace: bool) -> None:
    """Open the server, then read messages and answer them until the user leaves."""
    llm = create_llm_client(settings)

    # Everything inside this block shares one server process, so expenses added
    # by one message are still there for the next.
    async with connect_to_expense_server() as server:
        agent = ExpenseAgent(
            llm=llm,
            settings=settings,
            server=server,
            mcp_tools=(await server.list_tools()).tools,
            system_message=build_system_message(),
            approve=ask_user_to_approve,
            # With --trace, print each tool call as it happens; otherwise stay quiet.
            trace=print if show_trace else (lambda line: None),
            grounding=ExpenseGrounding(),
        )

        print("Expense chat. Tell me what you spent, or ask about your expenses.")
        print("Type 'exit' to leave.")
        # Say plainly where the expenses go. The server decides that (from its
        # settings) and tells every client in its instructions, so we ask the
        # server instead of guessing from our own environment.
        if "memory only" in (server.instructions or ""):
            print("Storage: MEMORY ONLY. Expenses will be lost when you leave this chat.")
            print("To save them, add this line to the .env file in the project folder, then restart:")
            print("  EXPENSE_DATABASE_URL=postgresql://expense_app@localhost:5432/expenses\n")
        else:
            print("Storage: PostgreSQL. Your expenses are saved.\n")

        while True:
            line = await read_line("You: ")
            if line is None or line.strip().lower() in EXIT_WORDS:
                break
            message = line.strip()
            if not message:
                continue
            if len(message) > MAX_MESSAGE_LENGTH:
                print(f"That message is too long (limit {MAX_MESSAGE_LENGTH} characters).\n")
                continue

            try:
                answer = await agent.ask(message)
            except LLMError as error:
                # The model could not be reached or failed. Say so and keep the
                # chat open: the server and everything recorded so far are fine.
                print(f"Could not get an answer: {error}\n")
                continue
            print(f"Assistant: {answer}\n")

    print("Bye.")


async def main() -> int:
    """Start the chat; return the process exit code."""
    show_trace = "--trace" in sys.argv[1:]

    try:
        settings = load_llm_settings()
    except SettingsError as error:
        print(f"Could not start: {error}", file=sys.stderr)
        return 1

    # Errors from the server connection arrive bundled in a group (several
    # things run at once inside the connection), hence `except*`. Python does
    # not allow `return` inside such a block, so we note the failure and return after.
    exit_code = 0
    try:
        await chat_session(settings, show_trace)
    except* MCPError:
        # The expense server did not start or went away. Its own explanation
        # (one line beginning with [expense-mcp-server]) is printed just above.
        print("Could not talk to the expense server. See the line above.", file=sys.stderr)
        exit_code = 1
    return exit_code


if __name__ == "__main__":
    try:
        sys.exit(anyio.run(main))
    except KeyboardInterrupt:
        print("\nBye.")
        sys.exit(0)
