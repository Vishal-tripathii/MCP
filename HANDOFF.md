# Handoff — Expense Tracker MCP Server

**Checkpoint:** 01-12-2026 · Phase 1 closed (Steps 1.1–1.22 + Part 10; Parts 11–12 skipped by the user) · Phase 2 done (Steps 2.1–2.5) · Phase 3 Steps 3.1–3.5 done plus two fixes · **Next: finish Step 3.6 (the user's final check of the chat with PostgreSQL)**
**Repo:** `github.com/Vishal-tripathii/MCP`, branch `main`. See `git log` for the latest commits.

This file lets any new session (Claude Code, Claude.ai, any AI) pick up exactly here.
Read it fully before doing anything. The detailed per-step log is in [PROGRESS.md](PROGRESS.md).

---

## 1. What the user is doing

Learning the **Model Context Protocol (MCP)** by building a project in phases:

| Phase | Goal | Status |
|---|---|---|
| **1** | Standalone **Expense MCP server**: 4 tools (`add_expense`, `get_expenses`, `update_expense`, `delete_expense`), stdio transport, Pydantic validation, in-memory storage, tested with **MCP Inspector**. No LLM. | **Done.** Parts 11–12 (checklist, concept questions) skipped at the user's request |
| **2** | Our own **MCP client + LLM**: connect to the server, discover the tools, let a local LLM (Hugging Face `mlx-lm`) choose and call them from plain sentences | **Done** (chat: `python -m expense_client`) |
| **3** | PostgreSQL (the Homebrew install on this Mac) instead of in-memory storage | **Built and working; Step 3.6 (the user's final check) is open** |
| Later | A2A, multi-user auth, maybe HTTP transport (FastAPI only then) | Not started |

The user's original plan was written for **TypeScript**. We switched to **Python** and follow the
same step order, translated. Understanding matters as much as working code: the plan ends with
concept questions the user must be able to answer.

---

## 2. How to work with this user (preferences, all confirmed)

1. **One step at a time.** Explain the step, do only that step, test it, then stop and wait for
   "go"/"next". Never scaffold several steps at once.
2. **Python only.** Don't show TypeScript side by side or as comparison.
3. **Learning-oriented comments in code**: a docstring per function plus comments explaining what
   each block does and *why*. Reference level: `src/expense_tracker/tools/add_expense.py`.
4. **After every completed step, update `PROGRESS.md`** (same section format as existing steps:
   Goal / What we did / Verified / Key idea / Files / Used by / To change; flip the step to ✅,
   add the next step as ⏳; update "Current status").
5. **Git:** commit **only when asked**, push **only when asked** (sometimes "commit, wait for my
   go to push"). Descriptive message: summary line + bullet body. **Never add Claude as
   co-author** (no `Co-Authored-By` trailer). Author is the user's git identity.
6. Explain in plain language when asked ("layman and smart"); use tables, short flows, examples.
7. Test every step for real (valid + invalid inputs) and report honestly, including problems
   found and fixed.

---

## 3. Environment

- **Current machine (since 01-12-2026): macOS 14, Apple M2, 8 GB RAM, zsh.** Python 3.14.6 at
  `/usr/local/bin/python3.14`; run things with `.venv/bin/python`. Node v22 for Inspector.
  The Windows details below are from the first machine and still apply there.
- Windows 11, PowerShell (Git Bash also available). Project root = repo root `MCP/` (the user
  doesn't want an `expense-tracker/` subfolder).
- Python **3.14.4**, virtual env `.venv/` (not committed). Activate: `.venv\Scripts\Activate.ps1`.
  No `uv`; use `venv` + `pip`. The project is installed editable: `.venv\Scripts\python -m pip install -e .`
- Node v25.9.0, only for MCP Inspector via `npx`.
- Dependencies (`pyproject.toml`): `mcp[cli]>=2.3,<3` (installed 2.3.0, includes pydantic
  2.14.4) and `tzdata` (Windows has no time-zone database). Build backend: hatchling.
- New `.venv` on another machine: `python -m venv .venv` then
  `.venv\Scripts\python -m pip install -e .`

### MCP Python SDK v2 facts (verified in this repo, differ from older tutorials)
- `FastMCP` was **renamed** to `MCPServer`: `from mcp.server.mcpserver import MCPServer`.
- Tools: `@server.tool(name=..., description=..., annotations=ToolAnnotations(...))`;
  `from mcp.types import ToolAnnotations` (fields `read_only_hint`, `destructive_hint`,
  `idempotent_hint`, `open_world_hint`, `title`).
- Expected failures: `raise ToolError(msg)` from `mcp.server.mcpserver.exceptions` → client gets
  `is_error=True` + `Error executing tool <name>: <msg>`. Argument validation failures are reported
  the same way automatically. **Any other exception** → client only sees `Error executing tool
  <name>` (details logged server-side). The server never crashes.
- `server.run()` defaults to stdio.
- In-memory testing through the real protocol: `async with mcp.Client(server) as c:` then
  `await c.list_tools()` / `await c.call_tool(name, args)`. Results: `.is_error`, `.content[0].text`,
  `.structured_content`. Run with `anyio.run(...)`.
- Returning a bare `list` from a tool gives one text block per item and **none** for an empty list
  → wrap lists in a model (we did: `ExpenseList`).
- The SDK **ignores unknown arguments** (no option to forbid). Safe here because tools pass only
  known fields on.

---

## 4. Key decisions

| Decision | Choice | Why |
|---|---|---|
| Language | Python | Later phases (client, agents) in Python too |
| MCP library | Official `mcp` SDK v2 (`MCPServer`) | Official, current |
| FastAPI | Not used | stdio needs no HTTP; revisit for a remote/HTTP phase |
| Validation | Pydantic via `Annotated` field types | Same types give runtime validation **and** the JSON Schema clients see |
| Transport | stdio | Local server launched by a client/Inspector. **Never print to stdout** (it is the protocol channel); logs go to stderr |
| Storage | In-memory dict | Learning focus is MCP; PostgreSQL later (only the repository changes) |
| Field names | snake_case (`payment_method`, `expense_date`) | Python convention; tool args use the same names |
| Date format | `DD-MM-YYYY` in and out (`DayMonthYearDate` type, `DATE_FORMAT = "%d-%m-%Y"`); real `date` inside Python | User preference; ISO/US/impossible dates rejected |
| `expense_date` | Calendar day, no time/zone → PostgreSQL `DATE` | A timestamp would shift days across UTC (29-11 00:00 IST = 28-11 18:30 UTC) |
| `created_at` | UTC, time-zone aware (`datetime.now(timezone.utc)`) → PostgreSQL `TIMESTAMPTZ` | Unambiguous; convert to IST only for display |
| "Today" | In user's time zone `Asia/Kolkata` (env `EXPENSE_TIMEZONE`) | 00:00–05:30 IST, UTC is still yesterday; UTC check would wrongly reject today's expenses |
| Business rule | Expense date can't be in the future (add + update) | Lives in the service, not the schema (needs clock + time zone) |
| Description | **Optional** (0–200 chars, `""` = none); changed 01-12-2026 at the user's request. Still required: amount, category, payment_method, expense_date | User preference. An argument is optional when its tool parameter has a default |
| Update | Partial: `id` + any of the 5 fields, at least one; `id`/`created_at` never change | Fixes the original plan, which could only update amount/description |

---

## 5. Architecture and code (what exists)

```text
MCP client (Inspector / later an LLM host)
   │  JSON-RPC over stdio
   ▼
MCPServer  ── server/mcp_server.py      create_expense_mcp_server(): identity + registers the 4 tools
   ▼
Tools      ── tools/*.py                thin adapters: args → service → result; ExpenseError → ToolError
   ▼
Service    ── services/expense_service.py   business rules (future dates, not found)
   ▼
Repository ── repositories/expense_repository.py   in-memory storage, ids, created_at
```

```text
src/expense_tracker/
├── __main__.py                 ✅ main() -> exit code: builds the server, server.run(transport="stdio");
│                                  log() to stderr; bad EXPENSE_TIMEZONE → message + exit 1; Ctrl+C → exit 0
├── server/mcp_server.py        ✅ create_expense_mcp_server() -> MCPServer; SERVER_NAME, SERVER_VERSION,
│                                  SERVER_INSTRUCTIONS; registers the four tools
├── models/expense.py           ✅ Category, PaymentMethod (StrEnum); DayMonthYearDate; frozen Expense model
├── schemas/expense_schema.py   ✅ Amount (>0), Description (optional, trimmed 0-200), ExpenseDate, ExpenseId (UUID);
│                                  AddExpenseInput, UpdateExpenseInput (extra="forbid", ≥1 field, .changes())
├── repositories/expense_repository.py ✅ ExpenseRepository: create/find_all/find_by_id/update/delete;
│                                  protects id/created_at; re-validates on update; instance `expense_repository`
├── services/expense_service.py ✅ ExpenseService(repository, timezone_name, clock); ExpenseError,
│                                  ExpenseNotFoundError, FutureExpenseDateError; instance `expense_service`
└── tools/
    ├── add_expense.py          ✅ register_add_expense_tool(server) → returns Expense
    ├── get_expenses.py         ✅ register_get_expenses_tool(server) → ExpenseList {expenses, count}; read-only
    ├── update_expense.py       ✅ register_update_expense_tool(server) → Expense; destructive + idempotent
    └── delete_expense.py       ✅ register_delete_expense_tool(server) → DeleteResult {deleted, id}; destructive
```

Each `register_*_tool(server)` takes the server as an argument; `create_expense_mcp_server()`
creates the one server and calls all four. Servers created in one process share the single
`expense_service` (one data store). All tools were tested through an in-memory `mcp.Client` (see PROGRESS.md for
every case). There is **no automated test suite yet**; checks were ad-hoc scripts.

---

## 6. Next steps (detailed plan)

### Phase 2 — MCP client + LLM (decided 01-12-2026) ✅ DONE
The user chose to skip Parts 11–12 and go straight to real LLM calls. History of the LLM
choice, in order (the FINAL CHOICE bullet below is what is in use):
- **First plan (dropped):** hosted Hugging Face Inference Providers via the `huggingface_hub`
  library (`InferenceClient`, chat completion with `tools=`).
  **Checked 01-12-2026:** HF's pricing page says **free accounts get no monthly credits** (PRO gets
  $2); calls then fail with HTTP 402 until credit is bought. Prices are tiny (default model
  `openai/gpt-oss-120b` ≈ $0.03 in / $0.15 out per million tokens; supports tools). If the
  user's first run returns 402, the choice is theirs: buy a little credit, or switch to a small
  local model. Tool-capable models and prices: `https://router.huggingface.co/v1/models` (public).
- **Result 01-12-2026:** the user's real run returned 403 (token lacked the inference
  permission; they fixed it) and then **402 (no credit)**. The user chose a **local model
  (Ollama)** instead of buying credit.
- **Ollama was tried and dropped:** `brew install ollama` fails on macOS 14 (no bottles; the
  source build needs full Xcode), and Claude was not permitted to unpack the official release
  binary. Not installed; don't retry unless the user asks.
- **FINAL CHOICE (Step 2.2 ✅): a local model via Hugging Face's `mlx-lm` library.**
  - Model `mlx-community/Qwen3-4B-Instruct-2507-4bit` (2.28 GB, Apache-2.0), already downloaded
    to `~/.cache/huggingface/hub`. `mlx-lm` is pip-installed in `.venv`.
  - Start it (own terminal, leave running): `.venv/bin/python -m expense_client.local_model`
    → OpenAI-compatible API on `http://127.0.0.1:8080/v1`. Ready at the log line `Starting httpd`.
  - Measured on this Mac (M2, 8 GB): first answer 4.7 s including model load; a tool-call
    request 3.6 s. Keep Docker Desktop closed while the model runs.
  - **Known weakness: date arithmetic.** With "today is 01-12-2026" it turned "yesterday" into
    `11-01-2026`. From Step 2.3 on, put today's and yesterday's dates in the system message
    explicitly and rely on the server's validation for the rest.
  - Hosted stays supported in code: `EXPENSE_LLM_PROVIDER=huggingface` + `HF_TOKEN` + credit.
  - Claude may not run code that reads the token file on this Mac, so hosted runs are
    user-only. The local provider never reads that file, so Claude can test it.
- **Client code so far** (`src/expense_client/`; never imports `expense_tracker`):
  `connection.py` (`connect_to_expense_server()`), `settings.py` (`load_llm_settings()`,
  provider `local`|`huggingface`), `llm.py` (`create_llm_client()`, `chat()`, `LLMError`),
  `local_model.py` (starts the model server), `tool_format.py`, `prompts.py`,
  `agent.py` (the loop), `grounding.py` (facts must come from the user), `__main__.py` (the chat).
- **Token:** the user created a fine-grained token (inference only). It goes in a git-ignored
  `.env` file as `HF_TOKEN=...` (chmod 600), written by the user. Never print it, never ask the
  user to paste it in chat, never commit it. A managed hook on this Mac (`file_protector.sh`)
  blocks Claude's shell commands that mention `.env`; respect it, don't work around it.
- **One LLM for both** adding expenses and answering questions (it calls `get_expenses`).
- **PostgreSQL is not needed for the LLM.** It comes after, in Docker (Docker Desktop is installed).

Planned steps (one at a time, same rules as Phase 1):
- **2.1 ✅** `src/expense_client/`: `connection.py` (`connect_to_expense_server()`, launches
  `sys.executable -m expense_tracker`, passes only allow-listed env vars) and `demo_tools.py`
  (`python -m expense_client.demo_tools`). The client never imports `expense_tracker`.
- **2.2 ✅** First LLM call (`python -m expense_client.demo_llm`), answered by the local model.
- **2.3 ✅** `tool_format.py` (`mcp_tools_to_llm_tools()`, inlines `$ref`), `prompts.py`
  (`build_system_message()`: routing rules + ready-made dates), `chat(..., tools)` with
  `temperature=0`, `demo_tool_choice.py`. The LLM picked the right tool for 10/10 test
  sentences **only after** the system message got explicit routing rules; the first draft sent
  "I spent 850 on dinner yesterday" to `get_expenses`. The server's `instructions` text is
  deliberately not passed to this small model (it lowered the score). Any prompt change must
  be re-tested on several sentences (table in PROGRESS.md, Step 2.3).
- **2.4 ✅** `agent.py`: `ExpenseAgent(llm, settings, server, mcp_tools, system_message, approve,
  trace)` with `await agent.ask(sentence)`; loop capped at 5 tool rounds; LLM output treated as
  untrusted (tool-name allow-list, JSON object check, size caps); tools with `destructive_hint`
  (update, delete) need the `approve` callback to return True. `demo_agent.py` runs sentences
  as one conversation and asks `[y/N]` on the terminal (no terminal = no). Verified end to end:
  add, total (₹2050 correct), update, delete, refused delete, future-date error relayed.
  Known quirks of the small model: sometimes an unneeded `get_expenses` round; occasional wrong
  category (movie → TRAVEL). The conversation list only grows (not trimmed yet).
- **2.5 ✅** `__main__.py`: `python -m expense_client` is the chat (`--trace` shows tool calls;
  `exit`/Ctrl+D/Ctrl+C leave; LLM errors don't end it; server-start failure = one line, exit 1).
  `grounding.py` (`ExpenseGrounding`): before `add_expense` runs, amount and payment method
  must appear in the user's own recent words, else nothing runs and the user is asked a fixed
  question; it also normalises aliases (gpay/paytm → UPI). `agent.py`: checks all requests of
  a round before running any; joins the user's answer to the original sentence as one message
  (a bare "cash" confuses the small model); trims history to 40 messages.
  **Lesson:** four rewordings of the system message each fixed some sentences and broke
  others; the rule only became reliable as code. Don't move it back into the prompt.
  Known misses (nothing wrong is saved, the user is just asked too much): two missing details
  answered one at a time; two different payment methods in one sentence.

**Demos deleted (01-12-2026, user's request):** `demo_tools.py`, `demo_llm.py`,
`demo_tool_choice.py` and `demo_agent.py` no longer exist; the step notes above mention them
only as history. To try a single sentence now, use the chat with `--trace`.

**Phase 2 is complete.** Run: model `.venv/bin/python -m expense_client.local_model` (own
terminal), chat `.venv/bin/python -m expense_client`.

### Phase 3 — PostgreSQL storage ⏳ NEXT: Step 3.6
Decided 01-12-2026 with the user: use the **Homebrew PostgreSQL 17 already on this Mac, not
Docker** (Docker Desktop + the local model is too tight on 8 GB).
- **Careful: this PostgreSQL holds eleven unrelated work databases** (`ckyc_*`,
  `kyc_gateway_*`, `insights_*`, ...) and superusers `postgres` and `nishiththakker`. Never
  touch them. Work only in database `expenses`, as role `expense_app`.
- Start/stop: `brew services run postgresql@17` (this session only; not auto-start) /
  `brew services stop postgresql@17`. Check: `pg_isready`.
- Connect: `psql -U expense_app -d expenses` or `postgresql://expense_app@localhost:5432/expenses`.
  Admin: `psql -U postgres -d postgres`. A bare `psql` fails (no role named after the macOS user).
- No password locally: `pg_hba.conf` is `trust` for local connections and the server listens on
  localhost only. Code must still take the address from an environment variable, never hard-code it.
- **3.1 ✅** Server started; role `expense_app` (not superuser) and database `expenses` (UTF8,
  owner `expense_app`, CONNECT revoked from PUBLIC) created; verified.
- **3.2 ✅** `db/schema.sql` (apply: `psql -U expense_app -d expenses -f db/schema.sql`; safe
  to re-run): table `expenses` with `id UUID PRIMARY KEY`, `amount NUMERIC(12,2) > 0`,
  `category`/`payment_method TEXT` + CHECK lists, `description TEXT NOT NULL DEFAULT ''` (≤200),
  `expense_date DATE`, `created_at TIMESTAMPTZ`, index on `created_at`. Constraints verified
  by inserting bad rows; table left empty. **Open point for 3.4:** PostgreSQL rounds amounts
  to 2 decimals silently (10.999 → 11.00) while Python accepts any positive float.
- **3.3 ✅** `psycopg[binary]` added; `src/expense_tracker/database.py`: `get_database_url()`
  (reads `EXPENSE_DATABASE_URL`; refuses a non-local host without `sslmode`), `connect()`
  (5 s timeout; `DatabaseConfigError` / `DatabaseUnavailableError` with safe messages, never
  the password), check command `python -m expense_tracker.database`. Local value:
  `postgresql://expense_app@localhost:5432/expenses`. Verified incl. rollback and `%s` parameters.
- **3.4 ✅** `repositories/postgres_expense_repository.py`: `PostgresExpenseRepository` (same five
  methods; `%s` parameters only; `update` limited to the `_UPDATABLE_COLUMNS` allow-list;
  one connection + transaction per method). One test battery run against both repositories:
  13/13 results identical. `Amount` now rounds to 2 decimals in the schema (settles the 3.2
  rounding point). **Not wired in yet:** the server still uses the in-memory repository.
- **3.5 ✅** Storage is chosen by one setting: `EXPENSE_DATABASE_URL` set → PostgreSQL, not set
  → memory (no separate `EXPENSE_STORAGE`). New `repositories/base.py` (`ExpenseStore`
  Protocol, `StorageError`, `create_expense_store()` with a startup check). Errors translate
  upward: psycopg → `StorageError` (repository) → `StorageUnavailableError` (service) →
  `ToolError` (tool). `get_expenses` gained the `except ExpenseError` it lacked. The client
  passes `EXPENSE_DATABASE_URL` to the server (`SERVER_ENV_VARS`). Verified across three
  separate server processes (add / restart / still there). The in-memory repository no longer
  has a module-level instance.
  - A command hook on this Mac (`command_validator.sh`) blocks shell commands containing
    destructive SQL such as dropping a database. Don't try to get round it; ask the user to run
    such a command if one is ever really needed.
- **Fixes after 3.5 (01-12-2026):** (1) descriptions were saved empty because the field text
  began "Optional… leave out"; reworded, and `grounding.py` blanks a description that is only a
  payment word. (2) The user kept losing expenses by starting the chat without the `export`.
  Now `database.load_env_file()` reads `EXPENSE_DATABASE_URL`/`EXPENSE_TIMEZONE` from the
  project's `.env` file at server startup (allow-listed keys only; real env vars win;
  `EXPENSE_ENV_FILE` = another file, or empty for none). The chat prints `Storage:
  PostgreSQL…` or `Storage: MEMORY ONLY…`, taken from the server's instructions.
  **The user must add the line to `.env` themselves** (Claude may not touch or read that file
  here). **When Claude tests, always set `EXPENSE_ENV_FILE`** to a scratch file or to empty, so
  the user's real file is never opened. The user rejected a separate settings file
  (`local_settings.toml`); don't propose it again.
- **3.6 ⏳ IN PROGRESS** Done: the user added three expenses with the address exported (in the
  table, with descriptions); Claude verified "no export, address from a settings file" with a
  test file. **Open, user's hands:** add the `EXPENSE_DATABASE_URL=…` line to the real settings
  file, start the chat from a fresh terminal with no export, confirm it says
  `Storage: PostgreSQL. Your expenses are saved.` and lists the expenses. Then mark 3.6 and
  Phase 3 done in PROGRESS.md.
- **After Phase 3 (suggest, then wait for "go"):** "better queries": totals and filters done in
  SQL (by month, by category) as new tools, so the small LLM stops doing arithmetic. Later
  options: HTTP transport, multi-user auth, A2A.
- **State of this Mac to remember:** PostgreSQL was started with `brew services run`, so it
  does not come back after a reboot. The local model server must be started by the user
  (`.venv/bin/python -m expense_client.local_model`). The table currently holds the user's
  three test expenses.

### Part 11 — Acceptance checklist (skipped by the user; optional later)
Project initialized · SDK installed · server starts · stdio configured · 4 tools registered ·
validation · repository · service · add/get/update/delete work · Inspector connects · tools
discoverable · invalid args rejected · errors don't crash the server · no stdout logging.

### Part 12 — Concept questions (skipped by the user; optional later)
1. MCP server vs MCP client. 2. Why a transport. 3. What happens on `tools/list`.
4. What happens on `tools/call`. 5. Why tools are separate from service/repository.
6. Python type hints vs Pydantic runtime validation. 7. Does an MCP server need an LLM?
8. Does the server know if a user, LLM or app called it? 9. Why stdio needs stdout clean.
10. What changes when the in-memory repository becomes PostgreSQL.
Quiz the user / explain on request; record answers or notes in PROGRESS.md.

### After Phase 1
- Optional cleanups offered to the user: bring comments in model/schemas/repository/service up
  to the tools' level; add a `pytest` suite (in-memory `mcp.Client` tests) in `tests/`.
- After Phase 2: PostgreSQL in Docker (only the repository changes), then possibly A2A.

---

## 7. How to resume in a new session

1. Read this file, then [PROGRESS.md](PROGRESS.md) (detailed log of every step).
2. Check state: `git status`, `git log --oneline -5`; make sure `.venv` exists (else recreate, §3).
3. Tell the user briefly what's done and what the next step is, then **wait for "go"**.
4. Do one step, test it, update PROGRESS.md (and this file's checkpoint line + §5/§6 when a
   step finishes), and stop.

If the user says **"continue MCP"**, that means exactly the above.
