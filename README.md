# Expense Tracker: an MCP learning project

A small expense tracker built step by step to learn the **Model Context Protocol (MCP)**.
It has two parts that talk only through MCP:

| Part | Folder | What it is |
|---|---|---|
| Server | `src/expense_tracker/` | An MCP server with four tools: `add_expense`, `get_expenses`, `update_expense`, `delete_expense`. Runs over stdio. Stores expenses in memory or in PostgreSQL. |
| Client | `src/expense_client/` | A terminal chat. A local LLM reads your sentence, picks a tool, and the client runs it on the server. |

```text
you ──► chat client ──(MCP, stdio)──────────────► expense server   (the tools)
            │
            └────────(chat completions, HTTP)───► local model      (the LLM)
```

## Requirements

- Python 3.11 or newer.
- For the chat with a local model: an Apple-silicon Mac (the model runs with `mlx-lm`).
  The first start downloads the model, about 2.3 GB.

## Setup

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
```

On Windows use `.venv\Scripts\python` in place of `.venv/bin/python`.

## Run the chat

Terminal 1, the model (leave it running; ready at `Starting httpd`):

```bash
.venv/bin/python -m expense_client.local_model
```

Terminal 2, the chat:

```bash
.venv/bin/python -m expense_client            # add --trace to see the tool calls
```

Then type, for example:

```text
You: I spent 300 on lunch today by cash
You: Paid 1500 electricity bill by UPI
You: how much have I spent in total?
You: exit
```

The chat starts and stops the expense server by itself. If you leave out the amount or how you
paid, it asks. Updates and deletes ask for a `y` first. Expenses are forgotten when you leave,
unless PostgreSQL is configured (below).

## Run only the server

```bash
.venv/bin/python -m expense_tracker
```

It waits silently for an MCP client on stdin. To explore it in a browser with MCP Inspector:

```bash
npx @modelcontextprotocol/inspector .venv/bin/python -m expense_tracker
```

## Settings (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `EXPENSE_TIMEZONE` | `Asia/Kolkata` | Time zone used to decide what "today" is |
| `EXPENSE_DATABASE_URL` | not set | PostgreSQL address, usually kept in the `.env` file. Set: expenses are kept in the database. Not set: kept in memory and lost when the server stops |
| `EXPENSE_ENV_FILE` | the project's `.env` | A different settings file to read, or empty to read none |
| `EXPENSE_LLM_PROVIDER` | `local` | `local` (mlx-lm on this machine) or `huggingface` (hosted; needs `HF_TOKEN` and account credit) |
| `EXPENSE_LLM_MODEL` | `mlx-community/Qwen3-4B-Instruct-2507-4bit` | Model to use |
| `EXPENSE_LLM_BASE_URL` | `http://localhost:8080/v1` | Address of the local model server |

## Keeping expenses in PostgreSQL

By default expenses live in memory. To keep them, create a database and table once:

```bash
psql -U postgres -d postgres -c "CREATE ROLE expense_app LOGIN"
psql -U postgres -d postgres -c "CREATE DATABASE expenses OWNER expense_app"
psql -U expense_app -d expenses -f db/schema.sql
```

Then save the database address once, in a file named `.env` in the project folder (it is
git-ignored). The server reads it every time it starts, from any terminal:

```bash
echo 'EXPENSE_DATABASE_URL=postgresql://expense_app@localhost:5432/expenses' >> .env
.venv/bin/python -m expense_tracker.database     # optional: checks the connection
```

The chat's first lines say `Storage: PostgreSQL. Your expenses are saved.` or `Storage: MEMORY
ONLY`. An environment variable of the same name, if set, takes priority over the file.
A database on another machine needs a password in the URL and `?sslmode=verify-full`.

## More

- [PROGRESS.md](PROGRESS.md): the build log, one section per step, with what was tested.
- [HANDOFF.md](HANDOFF.md): the plan, decisions and current checkpoint.
