# Handoff — Expense Tracker MCP Server

**Checkpoint:** 01-12-2026 · Phase 1, Steps 1.1–1.12 done · **Next: Step 1.13**
**Repo:** `github.com/Vishal-tripathii/MCP`, branch `main`. Last code commit `87394b5` (the four tools); this handoff was committed after it.

This file lets any new session (Claude Code, Claude.ai, any AI) pick up exactly here.
Read it fully before doing anything. The detailed per-step log is in [PROGRESS.md](PROGRESS.md).

---

## 1. What the user is doing

Learning the **Model Context Protocol (MCP)** by building a project in phases:

| Phase | Goal | Status |
|---|---|---|
| **1** | Standalone **Expense MCP server**: 4 tools (`add_expense`, `get_expenses`, `update_expense`, `delete_expense`), stdio transport, Pydantic validation, in-memory storage, tested with **MCP Inspector**. No LLM. | **In progress (Steps 1.13+ left)** |
| 2 | An **MCP client** that connects to the server, discovers the tools (`tools/list`) and calls them (`tools/call`) | Not started |
| Later | LLM/agents on top, PostgreSQL instead of in-memory storage, multi-user auth, maybe HTTP transport (FastAPI only then) | Not started |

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
| Update | Partial: `id` + any of the 5 fields, at least one; `id`/`created_at` never change | Fixes the original plan, which could only update amount/description |

---

## 5. Architecture and code (what exists)

```text
MCP client (Inspector / later an LLM host)
   │  JSON-RPC over stdio
   ▼
MCPServer  ── server/mcp_server.py      (Step 1.13, NOT written yet: placeholder)
   ▼
Tools      ── tools/*.py                thin adapters: args → service → result; ExpenseError → ToolError
   ▼
Service    ── services/expense_service.py   business rules (future dates, not found)
   ▼
Repository ── repositories/expense_repository.py   in-memory storage, ids, created_at
```

```text
src/expense_tracker/
├── __main__.py                 ⏳ placeholder docstring only (Step 1.14)
├── server/mcp_server.py        ⏳ placeholder docstring only (Step 1.13)
├── models/expense.py           ✅ Category, PaymentMethod (StrEnum); DayMonthYearDate; frozen Expense model
├── schemas/expense_schema.py   ✅ Amount (>0), Description (trimmed 1-200), ExpenseDate, ExpenseId (UUID);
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

Each `register_*_tool(server)` takes the server as an argument; Step 1.13 creates the one server
and calls all four. All tools were tested through an in-memory `mcp.Client` (see PROGRESS.md for
every case). There is **no automated test suite yet**; checks were ad-hoc scripts.

---

## 6. Next steps (detailed plan)

### Step 1.13 — Create the MCP server ⏳ NEXT
File `src/expense_tracker/server/mcp_server.py`:
- `create_expense_mcp_server() -> MCPServer`: `MCPServer(name="expense-mcp-server",
  version="1.0.0", instructions="...")` (instructions = short guide for clients/LLMs: what the
  server does, DD-MM-YYYY dates, use get_expenses to find ids before update/delete, delete is permanent).
- Call `register_add_expense_tool`, `register_get_expenses_tool`, `register_update_expense_tool`,
  `register_delete_expense_tool`; return the server.
- The server doesn't know how storage works; it only knows which capabilities it exposes.
- Test: `mcp.Client(create_expense_mcp_server())` → `tools/list` shows exactly 4 tools; server info
  name/version/instructions; one call per tool. Learning-level comments. Update PROGRESS.md.

### Step 1.14 — stdio entry point
File `src/expense_tracker/__main__.py`:
- `main()`: create the server, `server.run()` (stdio). Run with `python -m expense_tracker`.
- Diagnostics/logging only to **stderr** (e.g. `print(..., file=sys.stderr)` or `logging` to stderr),
  never stdout. Explain why (stdout carries the JSON-RPC messages).
- Startup failure (e.g. bad `EXPENSE_TIMEZONE`) → clear stderr message + non-zero exit.
- Optionally add `[project.scripts] expense-mcp-server = "expense_tracker.__main__:main"` to pyproject.

### Steps 1.15–1.16 — Run the server
- `.venv\Scripts\python -m expense_tracker`: it waits silently for JSON-RPC on stdin (expected;
  you don't type commands into it). Stop with Ctrl+C.
- Explain: Inspector launches its **own** copy of the server, so a separately started server is
  only a smoke test (two processes = two separate in-memory stores).

### Steps 1.17–1.22 — Test with MCP Inspector
- Start: `npx @modelcontextprotocol/inspector` and configure STDIO: **command** = full path to
  `.venv\Scripts\python.exe`, **arguments** = `-m expense_tracker`, working dir = repo root.
  (Alternative to check: `npx @modelcontextprotocol/inspector .venv\Scripts\python.exe -m expense_tracker`,
  or `mcp dev`. Verify which works on this machine.)
- 1.18 tool discovery: 4 tools listed, with descriptions, schemas and annotations.
- 1.19 `add_expense` with `{"amount": 850, "category": "FOOD", "description": "Dinner",
  "payment_method": "UPI", "expense_date": "29-11-2026"}` → returns id + created_at.
- 1.20 `get_expenses` → `{"expenses": [...], "count": 1}`.
- 1.21 `update_expense` `{"id": "<id>", "amount": 950, "description": "Dinner with friends"}`, then get again.
- 1.22 `delete_expense` `{"id": "<id>"}`, then get again → empty.

### Part 10 — Failure testing (in Inspector)
amount -100 / 0, invalid category, missing description, invalid UUID, future date, ISO date
`2026-11-29`, update with no fields, update/delete unknown id, empty list, restart server →
data gone, server survives every bad input. (All already verified in-process; now confirm via Inspector.)

### Part 11 — Acceptance checklist
Project initialized · SDK installed · server starts · stdio configured · 4 tools registered ·
validation · repository · service · add/get/update/delete work · Inspector connects · tools
discoverable · invalid args rejected · errors don't crash the server · no stdout logging.

### Part 12 — Concept questions (user must explain without looking)
1. MCP server vs MCP client. 2. Why a transport. 3. What happens on `tools/list`.
4. What happens on `tools/call`. 5. Why tools are separate from service/repository.
6. Python type hints vs Pydantic runtime validation. 7. Does an MCP server need an LLM?
8. Does the server know if a user, LLM or app called it? 9. Why stdio needs stdout clean.
10. What changes when the in-memory repository becomes PostgreSQL.
Quiz the user / explain on request; record answers or notes in PROGRESS.md.

### After Phase 1
- Optional cleanups offered to the user: bring comments in model/schemas/repository/service up
  to the tools' level; add a `pytest` suite (in-memory `mcp.Client` tests) in `tests/`.
- **Phase 2:** Python MCP client that launches the server over stdio
  (`mcp.Client(StdioServerParameters(...))`), lists tools dynamically and calls them; then LLM integration.

---

## 7. How to resume in a new session

1. Read this file, then [PROGRESS.md](PROGRESS.md) (detailed log of every step).
2. Check state: `git status`, `git log --oneline -5`; make sure `.venv` exists (else recreate, §3).
3. Tell the user briefly what's done and what the next step is, then **wait for "go"**.
4. Do one step, test it, update PROGRESS.md (and this file's checkpoint line + §5/§6 when a
   step finishes), and stop.

If the user says **"continue MCP"**, that means exactly the above.
