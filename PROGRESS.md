# Expense Tracker MCP Server — Build Log

A step-by-step record of how this project was built. Each step is self-contained so it can be
read as a walkthrough, handed to an AI as context, or modified/redone on its own.

## How to use this file

- **Read as a walkthrough:** go top to bottom; each step says what was done and why.
- **Hand to an AI:** share this file and say e.g. "modify Step 1.6 to also validate X". Each step
  lists the files it owns and what later steps depend on it, so the impact of a change is clear.
- **Change a step:** edit the files listed under *Files*, then check every step listed under
  *Used by* still works.

Step IDs are `<phase>.<step>` (e.g. `1.5` = Phase 1, Step 5) and never change once assigned.
They follow the original plan's numbering. Plan steps 3–4 (package/compiler config) are covered by
Step 1.2 here, and the plan's unnumbered "folder structure" part is logged as Step 1.3, so there is
no Step 1.4.

## Current status

| Phase | Goal | Status |
|---|---|---|
| 1 | Standalone Expense MCP server (4 tools, stdio, tested with MCP Inspector) | Done (Parts 11–12 skipped) |
| 2 | Our own MCP client + a local LLM (Hugging Face `mlx-lm`) that calls the tools | Done (Steps 2.1–2.5) |
| 3 | PostgreSQL storage, so expenses survive a restart | In progress — next: **Step 3.6** |

## Key decisions

| Decision | Choice | Why |
|---|---|---|
| Language | Python | Later phases (LLM client, agents) will be in Python too |
| MCP library | Official `mcp` SDK v2 (`MCPServer`) | Official SDK; v2 renamed `FastMCP` → `MCPServer` (`from mcp.server.mcpserver import MCPServer`) |
| Web framework | None (no FastAPI) | Phase 1 uses stdio, so HTTP adds nothing. Revisit for a remote/HTTP phase |
| Validation | Pydantic (comes with `mcp`) | Rejects bad tool arguments at runtime; generates the JSON Schema clients see |
| Transport | stdio | Simplest for a local server launched by an MCP client/Inspector |
| Storage | In-memory | Learning focus is MCP, not databases. Replaced by PostgreSQL later |
| Project location | Repo root (`MCP/`), package in `src/expense_tracker/` | User preference: no extra `expense-tracker/` folder |
| Date format | `DD-MM-YYYY` for input and JSON output; a real `date` inside Python | User preference. Stored as `date` so invalid days are rejected and dates sort/compare correctly |
| `expense_date` meaning | A calendar day: no time, no time zone. PostgreSQL column: `DATE` | Storing it as a timestamp shifts the day: `29-11 00:00 IST` = `28-11 18:30 UTC` |
| `created_at` meaning | An exact moment, always UTC and time-zone aware (`datetime.now(timezone.utc)`). PostgreSQL column: `TIMESTAMPTZ` | UTC is unambiguous and independent of server location. Convert to IST only for display. Never use bare `datetime.now()` or PostgreSQL `TIMESTAMP` (no zone) |
| "Today" for date rules | Computed in the user's time zone (`Asia/Kolkata`, configurable), not UTC or the server clock | Between 00:00 and 05:30 IST, UTC is still yesterday, so a UTC check would wrongly reject today's expenses as "future". Needs the `tzdata` package on Windows (Step 1.8) |

---

# Phase 1 — Expense Tracker MCP Server

**Goal:** a standalone MCP server exposing `add_expense`, `get_expenses`, `update_expense`,
`delete_expense` over stdio, validated with Pydantic, tested with MCP Inspector. No LLM yet.

**Architecture (request flow):**

```text
MCP client (Inspector) → MCP server → tool → service → repository → in-memory storage
```

Rule: tools contain no business or storage logic; they validate, call the service, format the reply.

---

## Step 1.1 — Check prerequisites ✅

**Goal:** confirm the machine has what the project needs.

**What we did:**
- Python 3.14.4 — runs the server.
- Node v25.9.0 — only needed to run MCP Inspector via `npx`.
- Git 2.54 — repo on branch `main`, remote `origin` on GitHub.
- `uv` is not installed; we use the built-in `venv` + `pip` instead.

**Files:** none.

**Used by:** every later step.

**To change:** if switching to `uv`, install it and replace `venv`/`pip` commands in Step 1.2.

---

## Step 1.2 — Create the project and install dependencies ✅

**Goal:** an isolated Python environment with the MCP SDK installed.

**What we did:**
```powershell
python -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install "mcp[cli]"
```
- Installed `mcp` 2.3.0 (includes `pydantic` 2.14.4). The `[cli]` extra adds the `mcp` command
  (`mcp dev` launches MCP Inspector against the server).
- Created `pyproject.toml` (project name + dependencies) and `.gitignore` (keeps `.venv/` and
  caches out of Git).
- Found that SDK v2 renamed `FastMCP` to `MCPServer`; verified the new import works.

**Activate the environment (PowerShell):**
```powershell
.venv\Scripts\Activate.ps1
```

**Files:** `pyproject.toml`, `.gitignore`, `.venv/` (not committed).

**Used by:** every later step.

**To change:** add dependencies to `dependencies` in `pyproject.toml`, then
`pip install -e .` again.

---

## Step 1.3 — Create the folder structure ✅

**Goal:** a package layout that keeps MCP, business logic and storage separate.

**What we did:**

```text
src/expense_tracker/
├── __main__.py              entry point: python -m expense_tracker
├── server/mcp_server.py     creates MCPServer, registers tools
├── tools/                   one file per MCP tool
│   ├── add_expense.py
│   ├── get_expenses.py
│   ├── update_expense.py
│   └── delete_expense.py
├── services/expense_service.py        business rules (knows nothing about MCP)
├── repositories/expense_repository.py storage (in-memory for now)
├── schemas/expense_schema.py          Pydantic input schemas for tool arguments
└── models/expense.py                  Expense model + Category / PaymentMethod enums
```

- Every folder has an `__init__.py` so it's an importable package.
- The plan's `types/` folder is named `models/` because `types` is a built-in Python module name.
- Added a `[build-system]` (hatchling) to `pyproject.toml` and installed the project in editable
  mode (`pip install -e .`) so `expense_tracker` is importable and code edits apply immediately.
- Each file currently holds only a one-line docstring describing its job.

**Files:** everything under `src/expense_tracker/`, `pyproject.toml` (`[build-system]`).

**Used by:** Steps 1.5 onward.

**To change:** adding a tool = add a file in `tools/` and register it in `server/mcp_server.py`
(Step 1.13). Renaming a folder means updating imports in every file that uses it.

---

## Step 1.5 — Define the Expense model ✅

**Goal:** one shared definition of what a stored expense looks like.

**What we did:** in `models/expense.py`:
- `Category` enum: `FOOD`, `TRAVEL`, `SHOPPING`, `BILLS`, `OTHER`.
- `PaymentMethod` enum: `UPI`, `CASH`, `CARD`.
- `Expense` Pydantic model:

  | Field | Type | Notes |
  |---|---|---|
  | `id` | `str` | UUID, generated by the repository (Step 1.7) |
  | `amount` | `float` | |
  | `category` | `Category` | only the 5 values above |
  | `description` | `str` | |
  | `payment_method` | `PaymentMethod` | only the 3 values above |
  | `expense_date` | `DayMonthYearDate` | real date, written as `DD-MM-YYYY`, e.g. `"29-11-2026"` |
  | `created_at` | `datetime` | set by the repository |

- `DayMonthYearDate` is a reusable date type (defined once here, also used by the schemas in 1.6):
  - **Input:** accepts only `DD-MM-YYYY` text and turns it into a Python `date`. `2026-11-29`
    (ISO), `11-29-2026` (US) and `31-02-2026` (no such day) are rejected.
  - **Output:** written back as `DD-MM-YYYY` only when producing JSON. Inside Python it stays a
    `date` (`when_used="json"`), so the repository stores a real date, not text.
  - **JSON Schema:** tells clients it's a string matching `^\d{2}-\d{2}-\d{4}$`, example `29-11-2026`.
  - The format lives in one constant, `DATE_FORMAT = "%d-%m-%Y"`.
- Enums are `StrEnum`, so they behave like plain strings and appear as `"FOOD"` in JSON.
- The model is **frozen** (read-only). Updates make a new copy, so `id` and `created_at` can't
  be overwritten by accident.
- Field names are snake_case (`payment_method`, `expense_date`), the Python convention. Tool
  arguments and JSON output use the same names.

**Verified:** a valid expense serialises to JSON; `category="PIZZA"` and
`expense_date="45-13-2026"` are rejected; changing a field on an existing expense raises an error.

**Example stored expense (JSON):**
```json
{"id": "exp-001", "amount": 850.0, "category": "FOOD", "description": "Dinner",
 "payment_method": "UPI", "expense_date": "29-11-2026", "created_at": "2026-11-30T17:36:15Z"}
```

**Key idea:** this model checks *types* (is it a date? a known category?). Rules about tool
input — amount must be positive, description not empty — live in the input schemas (Step 1.6).

**Files:** `src/expense_tracker/models/expense.py`.

**Used by:** schemas (1.6), repository (1.7), service (1.8), tools (1.9–1.12).

**To change:**
- New category or payment method: add a line to the enum. Schemas and tools pick it up automatically.
- New field: add it to `Expense`, then to the add/update schemas (1.6) and the repository's
  create step (1.7).
- Money precision: switch `amount` from `float` to `Decimal` if rounding matters.

---

## Step 1.6 — Input schemas ✅

**Goal:** reject bad tool arguments at runtime, before any business logic runs. Arguments come
from an MCP client, often written by an LLM, so they can't be trusted.

**What we did:** in `schemas/expense_schema.py`, two kinds of definitions:

1. **Field types:** reusable rules for one argument. The tools (1.9–1.12) will use these as
   parameter types, so the rules also appear in the JSON Schema clients see in `tools/list`.

   | Type | Rule |
   |---|---|
   | `Amount` | number, greater than 0 |
   | `Description` | text, surrounding spaces trimmed, 1–200 characters (so `"   "` is rejected) |
   | `ExpenseDate` | real date in `DD-MM-YYYY` (e.g. `29-11-2026`); other formats rejected |
   | `ExpenseId` | valid UUID |

2. **Input models:** a whole set of arguments, handed from tools to the service.
   - `AddExpenseInput`: all five fields required.
   - `UpdateExpenseInput`: every field optional, including `category`, `payment_method` and
     `expense_date`, which the original plan couldn't update. At least one field must be given.
     `.changes()` returns only the fields provided.
   - Both use `extra="forbid"`, so unknown fields (e.g. `id`, `created_at`) are rejected, not
     silently ignored. That makes it impossible to overwrite `id` or `created_at` through an update.

**Verified:**

| Input | Result |
|---|---|
| valid add (description `"  Dinner "`) | accepted, description trimmed to `"Dinner"` |
| amount `-100` / `0` | rejected: must be greater than 0 |
| category `"PIZZA"` | rejected: lists the 5 allowed values |
| description `"   "` | rejected: at least 1 character |
| missing description | rejected: field required |
| expense_date `"29-11-2026"` | accepted, stored as `date(2026, 11, 29)`, output as `"29-11-2026"` |
| expense_date `"2026-11-29"` / `"11-29-2026"` / `"31-02-2026"` / `"banana"` | rejected: must be a real date in DD-MM-YYYY |
| extra field `id` | rejected: extra inputs not permitted |
| update amount + description | accepted |
| update category only | accepted |
| update with no fields | rejected: provide at least one field |
| update `created_at` | rejected: extra inputs not permitted |

**Key idea:** schemas check that input is *well-formed* (right types, sensible ranges). Rules
that depend on the situation, such as "no future dates" or "does this ID exist?", belong in
the service (1.8).

**Files:** `src/expense_tracker/schemas/expense_schema.py`.

**Used by:** service (1.8), tools (1.9–1.12).

**To change:**
- Tighten or loosen a rule (e.g. max amount, longer descriptions): edit the field type. Every
  model and tool using it picks up the change.
- New updatable field: add it to `Expense` (1.5) and to both input models here.

---

## Step 1.7 — In-memory repository ✅

**Goal:** a storage layer that only stores and retrieves, with no business rules and no MCP
knowledge, so it can later be swapped for PostgreSQL without touching anything else.

**What we did:** `ExpenseRepository` in `repositories/expense_repository.py`, plus one shared
instance, `expense_repository`, for the whole server process.

| Method | Does | Returns |
|---|---|---|
| `create(data: AddExpenseInput)` | generates `id` (UUID4) and `created_at` (`datetime.now(timezone.utc)`), stores the expense | the new `Expense` |
| `find_all()` | lists every expense, in the order added | a **new** list (callers can't change storage through it) |
| `find_by_id(id)` | looks one up | `Expense` or `None` |
| `update(id, changes)` | merges changes into a new `Expense` and **re-validates** it | updated `Expense`, or `None` if the ID doesn't exist |
| `delete(id)` | removes it | `True` if deleted, `False` if not found |

- Storage is a `dict` of id → `Expense`: fast lookup by ID, keeps insertion order.
- `id` and `created_at` are **protected**: `update()` drops them even if a caller passes them.
  This is a second safety net behind the schema's `extra="forbid"` (1.6).
- `update()` rebuilds the expense with `Expense.model_validate(...)`, so bad data can't reach
  storage even if a caller skips the input schema.
- IDs can be passed as a `UUID` or a string; they're stored as strings.
- Returns `None` / `False` for "not found" instead of raising. Deciding what "not found" means
  for the user is the service's and tools' job.

**Verified:**

| Check | Result |
|---|---|
| list when empty | `[]` |
| create | UUID generated; `created_at` is UTC; date output as `29-11-2026` |
| list / find by ID | 1 expense / found |
| find unknown ID | `None` |
| update amount, description, date | changed; `id` and `created_at` unchanged |
| update passing `id` and `created_at` | both ignored |
| update with `amount="lots"` directly | rejected by re-validation |
| caller clears the list it got back | storage still has 1 expense |
| update unknown ID | `None` |
| delete, then list | `True`, then `[]` |
| delete same ID again | `False` |

**Key idea:** this is the only file that knows *how* expenses are stored. For PostgreSQL we
rewrite these five methods with SQL (`expense_date DATE`, `created_at TIMESTAMPTZ`); the
service, tools and schemas don't change.

**Files:** `src/expense_tracker/repositories/expense_repository.py`.

**Used by:** service (1.8).

**To change:**
- Move to PostgreSQL: keep the method names and return types, replace the dict with SQL.
- New protected field (e.g. `user_id` when multi-user arrives): add it to `_PROTECTED_FIELDS`
  and set it in `create()`.

---

## Step 1.8 — Expense service ✅

**Goal:** the business rules, between tools and repository. Knows nothing about MCP.

```text
tool:       "the client asked to add this expense"
service:    "is that allowed?"   (rules that depend on context, like today's date)
repository: "store it"
```

**What we did:**
- Added `tzdata` to `pyproject.toml` (Windows has no built-in time-zone database) and reinstalled.
- `ExpenseService` in `services/expense_service.py`:

  | Method | Rule | On failure |
  |---|---|---|
  | `add_expense(data)` | expense date can't be after today | `FutureExpenseDateError` |
  | `get_expenses()` | none | never fails; empty list if no expenses |
  | `update_expense(id, data)` | if the date changes, it can't be after today; ID must exist | `FutureExpenseDateError` / `ExpenseNotFoundError` |
  | `delete_expense(id)` | ID must exist | `ExpenseNotFoundError` |

- **"Today" uses the user's time zone:** `today()` takes the current UTC time and converts it
  to `Asia/Kolkata` before taking the date. Change it with the `EXPENSE_TIMEZONE` environment
  variable; an invalid name fails at startup with a clear message.
- **The clock is a parameter** (default: real UTC time), so tests can pretend it's any moment.
- **Errors:** all inherit from `ExpenseError` and carry a user-readable message, e.g.
  `Expense date 01-12-2026 is in the future (today is 30-11-2026)`. Tools (1.9–1.12) will catch
  `ExpenseError` and return it as an MCP error result.
- The repository and time zone are passed in (`ExpenseService(repository, timezone_name, clock)`),
  so switching to PostgreSQL means passing a different repository. A shared instance,
  `expense_service`, is created at the bottom of the file for the tools to use.

**Verified** (clock fixed at `29-11-2026 20:30 UTC` = `30-11-2026 02:00 IST`, the tricky window):

| Check | Result |
|---|---|
| UTC date vs service "today" | UTC says 29-11, service says **30-11** |
| add expense dated 30-11 (today in India) | accepted |
| add expense dated 01-12 | rejected: future date |
| update date to 05-12 | rejected: future date |
| update amount only | accepted (no date check needed) |
| update / delete unknown ID | rejected: expense not found |
| delete, then delete again | first works, second: not found |
| same "30-11" request with time zone set to UTC | rejected. This is the bug a UTC-based check would cause |
| time zone `Mars/Base` | startup error: unknown time zone |
| real shared service | `Asia/Kolkata`, today = 30-11-2026 |

**Key idea:** the schema (1.6) asks "is this a valid date?"; the service asks "is this date
allowed *right now, for this user*?". The second needs context (clock, time zone, later the
user's account), which is why it lives here and not in the schema.

**Files:** `src/expense_tracker/services/expense_service.py`, `pyproject.toml` (`tzdata`).

**Used by:** tools (1.9–1.12).

**To change:**
- New business rule (e.g. max amount per day): add a check method and call it in `add_expense`
  / `update_expense`; raise a new `ExpenseError` subclass.
- Different time zone: set `EXPENSE_TIMEZONE`; per-user zones later would come from the user's
  profile instead.
- PostgreSQL: pass the new repository to `ExpenseService(...)`. No other change here.

---

## Step 1.9 — `add_expense` tool ✅

**Goal:** the first MCP code: expose "add an expense" as an MCP tool. The tool is a thin
adapter: MCP arguments in → service → MCP result out. No business or storage logic.

**What we did:** `register_add_expense_tool(server)` in `tools/add_expense.py` registers the
tool on a given `MCPServer` with `@server.tool(...)`:

- **Name and description:** `add_expense`, "Record a new expense. Dates use DD-MM-YYYY and can't
  be in the future…". The description is what an LLM reads to decide when and how to call it.
- **Parameters** typed with the schema's field types (`Amount`, `Description`, `ExpenseDate`,
  plus the enums). The SDK turns them into the tool's **input JSON Schema** and validates every
  call against them *before* our function runs.
- **Return type `Expense`:** the SDK sends it back twice: as JSON text (`content`) and as
  structured data (`structuredContent`), and advertises an **output schema** in `tools/list`.
- **Annotations** (hints for clients): not read-only, not destructive, not idempotent (calling
  twice creates two expenses), closed world (only our own storage).
- **Errors:** the service's `ExpenseError` is re-raised as the SDK's `ToolError`.

**How SDK v2 reports tool failures** (read from the SDK source):

| What happened | Client receives (`is_error=True`) | Server keeps running? |
|---|---|---|
| arguments fail the input schema | `Error executing tool add_expense: 1 validation error … <field> <reason>` | yes |
| tool raises `ToolError` (an expected refusal) | `Error executing tool add_expense: <our message>` | yes |
| tool raises anything else (a bug/crash) | only `Error executing tool add_expense`. Details stay in the server log, never leaked | yes |

**Verified** through a real MCP client connected in memory (`mcp.Client(server)`):

| Call | Result |
|---|---|
| `tools/list` | `add_expense` with description, annotations, input schema (types, `exclusiveMinimum: 0`, `minLength`/`maxLength`, enums, DD-MM-YYYY pattern + example) and output schema |
| valid expense | success; returns the expense with generated `id`, date `29-11-2026`, UTC `created_at` |
| date `25-12-2026` | error: `Expense date 25-12-2026 is in the future (today is 01-12-2026)` |
| amount `-100` | error: `amount: Input should be greater than 0` |
| date `2026-11-29` | error: `Date must be a real date in DD-MM-YYYY format` |
| missing description | error: `description: Field required` |
| extra argument `id: "x"` | **ignored**, expense created with a generated id (see note) |

**Note on extra arguments:** the SDK ignores unknown arguments and has no option to reject
them. That's safe here, because the tool only passes the five known fields to the service, so a
client-supplied `id` can never reach storage. The strict `extra="forbid"` in the input models
(1.6) still protects the service when it's called directly.

**Key idea:** the same Python types do three jobs: runtime validation, the JSON Schema clients
discover through `tools/list`, and editor type checking.

**Files:** `src/expense_tracker/tools/add_expense.py`.

**Used by:** server setup (1.13), which calls `register_add_expense_tool(server)`.

**To change:**
- Better tool selection by an LLM: improve the `description` and parameter descriptions.
- Different response shape (e.g. `{"success": true, "expense": …}` like the original plan): change
  the return type to a small wrapper model.

---

## Step 1.10 — `get_expenses` tool ✅

**Goal:** a tool that lists every expense. No arguments, never changes data.

**What we did:** `register_get_expenses_tool(server)` in `tools/get_expenses.py`:

- **No parameters:** input schema is an empty object; clients call it with `{}`.
- **Annotations:** `read_only_hint=True`, `idempotent_hint=True`. The safest kind of tool:
  clients may call or retry it freely.
- **Response model `ExpenseList`:** `{"expenses": [...], "count": N}`, oldest first.
- No `ToolError` handling: the service can't refuse this request. A crash would still be caught
  by the SDK as a generic tool error.

**Problem found and fixed:** the first version returned `list[Expense]` directly. Testing showed
the SDK then sends **one text block per expense**, and **no text at all for an empty list**. A
client that reads only the text (common for LLM hosts) would see nothing instead of "no
expenses". Wrapping the list in one object gives exactly one text block every time.

**Verified** through an in-memory MCP client:

| Call | Result |
|---|---|
| `tools/list` | empty input schema; output schema with `expenses` and `count` |
| no expenses | 1 text block: `{"expenses": [], "count": 0}` |
| after adding Dinner, Taxi | 1 text block, `count: 2`, order Dinner → Taxi, dates `29-11-2026` |
| call again | identical answer (idempotent) |

**Key idea:** test what the client actually *receives*, not just what the function returns. The
SDK's conversion of return values (list vs object, empty vs not) changes what a client sees.

**Files:** `src/expense_tracker/tools/get_expenses.py`.

**Used by:** server setup (1.13).

**To change:**
- Filtering (e.g. by category or date range): add optional parameters here, and a matching
  method in the service and repository.
- Large lists: add `limit` / `offset` parameters so responses stay small for LLMs.

---

## Step 1.11 — `update_expense` tool ✅

**Goal:** a tool that changes one or more fields of an existing expense ("partial update").

**What we did:** `register_update_expense_tool(server)` in `tools/update_expense.py`:

- **Parameters:** `id` (required, UUID) plus `amount`, `category`, `description`,
  `payment_method`, `expense_date`, all optional (default `None` = leave unchanged). Given
  values follow the same rules as `add_expense`. Unlike the original plan, every user field can
  be updated.
- **Annotations:** `destructive_hint=True` (old values are overwritten and can't be
  recovered), `idempotent_hint=True` (the same update twice gives the same result).
- **Two layers of error handling:**
  1. Building `UpdateExpenseInput` can fail with "no fields given". That check runs *inside* our
     function, after the SDK's argument validation, so we catch the `ValidationError` and raise
     `ToolError` ourselves. Otherwise the SDK would treat it as a crash and send only a generic
     error.
  2. The service's `ExpenseError` (not found, future date) → `ToolError` with its message.
- Returns the updated `Expense`.

**Verified** through an in-memory MCP client:

| Call | Result |
|---|---|
| `tools/list` | only `id` required; 6 parameters; destructive + idempotent hints |
| amount 950 + description | updated; other fields unchanged |
| category, payment method, date | updated (fields the original plan couldn't change) |
| same update again | same result (idempotent) |
| only `id`, no fields | error: `Provide at least one field to update` |
| date `25-12-2026` | error: future date |
| amount `0` / category `PIZZA` / id `abc` / no `id` | error: argument validation, naming the field |
| unknown UUID | error: `Expense not found: <id>` |
| extra `created_at` + amount | amount updated, `created_at` ignored |
| final check via `get_expenses` | latest values stored; `id` and `created_at` unchanged |

**Key idea:** "optional" needs a value that means "not given". Here it's `None`, so an update
can't set a field *to* empty. That's fine, since no field may be empty anyway.

**Files:** `src/expense_tracker/tools/update_expense.py`.

**Used by:** server setup (1.13).

**To change:**
- New updatable field: add an optional parameter here and pass it into `UpdateExpenseInput`
  (after adding it to the model and schema, Steps 1.5–1.6).

---

## Step 1.12 — `delete_expense` tool ✅

**Goal:** a tool that permanently removes one expense by id.

**What we did:** `register_delete_expense_tool(server)` in `tools/delete_expense.py`:

- **Parameter:** `id` (required, UUID).
- **Response model `DeleteResult`:** `{"deleted": true, "id": "<id>"}`, a structured
  confirmation like the other tools, echoing the id so the caller can check it was the right one.
- **Annotations:** `destructive_hint=True`, `idempotent_hint=True` (repeating it has no further
  effect on the data; the second call just reports "not found").
- **Description** says plainly: "This cannot be undone."
- The service's `ExpenseNotFoundError` → `ToolError` with its message.

**Safety (from the plan's note):** the server can only *describe* a tool as destructive. It's
the MCP client's (host app's) job to ask the user before calling it, and `destructive_hint` is
the signal for that. A real finance app would also need user authorization, not just a valid
id. That comes with multi-user support later.

**Verified** through an in-memory MCP client:

| Call | Result |
|---|---|
| `tools/list` | `id` required; output `deleted`, `id`; destructive + idempotent hints |
| delete "Dinner" (of Dinner, Lunch) | `{"deleted": true, "id": …}`; `get_expenses` then shows only Lunch |
| delete the same id again | error: `Expense not found: <id>` |
| unknown UUID | error: `Expense not found: <id>` |
| id `not-a-uuid` / no id | error: argument validation |
| final check | Lunch untouched |

**Key idea:** annotations are how a server tells clients *how risky* a tool is. All four tools now
form a clear risk ladder: `get_expenses` (read-only) → `add_expense` (adds) → `update_expense`
(overwrites) → `delete_expense` (removes).

**Files:** `src/expense_tracker/tools/delete_expense.py`.

**Used by:** server setup (1.13).

**To change:**
- "Soft delete" (recoverable): add a `deleted_at` field to `Expense`, have the repository set it
  instead of removing the expense, and hide deleted expenses in `find_all()`. The tool itself
  wouldn't change.

---

## Step 1.13 — Create the MCP server ✅

**Goal:** create the one `MCPServer` and attach the four tools to it, so there is a single
object that answers "who are you?" and "what can you do?".

**What we did:** `server/mcp_server.py`:

- **`create_expense_mcp_server() -> MCPServer`** builds the server, calls the four
  `register_*_tool(server)` functions and returns it.
- **Identity constants:** `SERVER_NAME = "expense-mcp-server"`, `SERVER_VERSION = "1.0.0"`.
- **`SERVER_INSTRUCTIONS`:** a short guide sent to every client when it connects. It covers what
  spans several tools: dates are `DD-MM-YYYY` and not in the future, call `get_expenses` to find
  an id before `update_expense`/`delete_expense`, delete is permanent, data is in memory only.
- It is a **function**, not a module-level `server = ...`, so importing the file does nothing and
  each caller (entry point, test) gets its own server.
- It only **builds** the server. Choosing the transport and running it is Step 1.14.

**What a client gets from this file:**

| Client request | Answered with |
|---|---|
| `initialize` | name, version, instructions, capabilities |
| `tools/list` | the four tools, in registration order |
| `tools/call` | routed to the matching tool function |

**Verified** through an in-memory MCP client (`mcp.Client(create_expense_mcp_server())`):

| Check | Result |
|---|---|
| server info | name `expense-mcp-server`, version `1.0.0`, instructions match |
| `tools/list` | exactly `add_expense`, `get_expenses`, `update_expense`, `delete_expense`, each with its schema and annotations |
| prompts / resources | 0 / 0 (we expose tools only) |
| add → get → update → get → delete → get | all succeed; list ends empty |
| future date `01-01-2099` | error: `Expense date 01-01-2099 is in the future (today is 01-12-2026)` |
| delete the same id again | error: `Expense not found: <id>` |
| unknown tool `no_such_tool` | error: `Unknown tool: no_such_tool` |
| `get_expenses` after those errors | works: the server survived |
| importing the module | prints nothing (stdout stays clean for stdio) |

**Found while testing:**

- Two servers from `create_expense_mcp_server()` are separate objects but **share one data
  store**: an expense added through one is visible through the other. The tools import the single
  `expense_service` instance, so "fresh server" does not mean "fresh data". Fine for one running
  server; a future `pytest` suite must reset the store between tests (or the factory must accept
  a service).
- The server advertises `prompts` and `resources` capabilities although both lists are empty.
  That is the SDK's default, not something we set.
- This machine is macOS, so the venv Python is `.venv/bin/python` (the Windows path in earlier
  steps is `.venv\Scripts\python`). `.venv` was recreated here with `python3.14 -m venv .venv`
  and `pip install -e .`.

**Key idea:** the server is a catalogue, not the logic. It knows *which* capabilities exist and
who it is; it has no idea expenses live in a dict. Swapping storage for PostgreSQL later won't
touch this file.

**Files:** `src/expense_tracker/server/mcp_server.py`.

**Used by:** stdio entry point (1.14); Inspector testing (1.17–1.22); the Phase 2 client.

**To change:**
- New tool: write `tools/<name>.py` with a `register_<name>_tool(server)` function and add one
  call here.
- Guidance for LLMs that spans tools: edit `SERVER_INSTRUCTIONS`. Rules for a single tool go in
  that tool's `description` instead.
- New release: bump `SERVER_VERSION` (and `version` in `pyproject.toml`).

---

## Step 1.14 — stdio entry point ✅

**Goal:** make the server startable: `python -m expense_tracker` runs it over stdio.

**What we did:** `__main__.py` (the file Python runs for `python -m <package>`):

- **`main() -> int`** builds the server, runs it with `server.run(transport="stdio")` and returns
  the exit code (`0` normal stop, `1` could not start). The last line is `sys.exit(main())`.
- **`log(message)`** prints to **stderr** with a `[expense-mcp-server]` prefix. Nothing in the
  project prints to stdout.
- **Startup failure:** the server import sits *inside* `main()`. Importing it loads the service,
  which reads `EXPENSE_TIMEZONE` immediately, so a bad value raises `ValueError` during the
  import. Importing inside the `try` lets us print one clear line and exit `1` instead of a
  traceback. Only `ValueError` (a config mistake) is caught; any other exception is a bug and
  keeps its traceback.
- **Stopping:** Ctrl+C is caught and treated as a normal stop. `server.run()` also returns by
  itself when the client closes stdin (disconnects).
- **`pyproject.toml`:** `[project.scripts] expense-mcp-server = "expense_tracker.__main__:main"`
  installs an `expense-mcp-server` command that does the same as `python -m expense_tracker`.
  (Needs `pip install -e .` again after adding it.)

**How stdio works:**

```text
MCP client  ── starts the server as a child process
   │  writes JSON-RPC requests  ──► server's stdin
   ◄── reads JSON-RPC replies   ──  server's stdout   (protocol only, nothing else)
                                    server's stderr   (logs, diagnostics)
```

**Verified** by launching the server as a **real subprocess** (first test through the actual
transport, not in memory):

| Check | Result |
|---|---|
| `mcp.Client(StdioServerParameters(command=".venv/bin/python", args=["-m", "expense_tracker"]))` | connects; name `expense-mcp-server`, version `1.0.0`; 4 tools |
| add → update → get → bad amount → delete → get, over stdio | all correct; bad amount rejected; list ends empty |
| same run via the `expense-mcp-server` command | identical results |
| raw JSON-RPC written to stdin by hand (`initialize`, `tools/list`, `tools/call`) | every stdout line is valid JSON; nothing extra on stdout |
| started with no client, left 2 s | still running, silent on stdout |
| Ctrl+C (SIGINT) | stderr `Stopped by Ctrl+C.`; exit `0` |
| stdin closed (client disconnects) | stderr `Client disconnected. Stopped.`; exit `0` |
| `EXPENSE_TIMEZONE=Mars/Olympus` | stderr `Could not start: Unknown time zone 'Mars/Olympus' (set EXPENSE_TIMEZONE correctly)`; exit `1`; stdout empty |
| `EXPENSE_TIMEZONE=Europe/London` | starts normally |

**Found while testing:**

- The SDK writes its own log lines to stderr too (e.g. `INFO Tool 'add_expense' rejected
  arguments: ['amount']` on a validation failure), so they don't disturb the protocol either.
- Each launch is a new process with an empty store: the two test runs above did not see each
  other's expenses. This is what Steps 1.15–1.16 explain for Inspector.

**Key idea:** in a stdio server, stdout belongs to the protocol. One stray `print()` puts
non-JSON text into the message stream and the client can no longer parse it. Humans read stderr.

**Files:** `src/expense_tracker/__main__.py`, `pyproject.toml`.

**Used by:** running the server (1.15–1.16); MCP Inspector (1.17–1.22); the Phase 2 client,
which launches this same command.

**To change:**
- Different transport later (HTTP): change the `server.run(...)` call here; tools, service and
  repository stay as they are.
- More detailed logging: use the `logging` module with a stderr handler instead of `log()`.
- New startup setting: read and validate it before `server.run()`, and report a bad value the
  same way (`log(...)`, `return 1`).

---

## Steps 1.15–1.16 — Run the server ✅

**Goal:** start the server by hand, see what a stdio server looks like while running, and
understand why MCP Inspector launches its own copy.

**What we did:** no new code. Ran the server and observed it.

**How to run it** (from the repo root):

| Command | Notes |
|---|---|
| `.venv/bin/python -m expense_tracker` | macOS/Linux (Windows: `.venv\Scripts\python -m expense_tracker`) |
| `.venv/bin/expense-mcp-server` | the installed command; same thing |

It prints one line on **stderr** and then waits. That is correct: it is not a chat prompt, it is
waiting for JSON-RPC messages on stdin. Stop it with Ctrl+C.

**Where the `expense-mcp-server` command comes from:** `pip install -e .` reads
`[project.scripts]` in `pyproject.toml` and writes a small launcher file,
`.venv/bin/expense-mcp-server`, that does `from expense_tracker.__main__ import main` and
`sys.exit(main())`. `pyproject.toml` is read only at install time, never while the server runs.

**Verified:**

| Check | Result |
|---|---|
| start with no client | stderr: `expense-mcp-server 1.0.0 running on stdio. Waiting for a client (Ctrl+C to stop).`; stdout silent |
| pipe in the junk line `hello`, then a real `ping` request | junk ignored; `ping` answered with `{"jsonrpc":"2.0","id":1,"result":{}}`; server survived |
| stdin closes | `Client disconnected. Stopped.`; exit `0` |
| two server processes: add an expense in A, list in B | A count `1`, B count `0` |
| start a third process afterwards | count `0`: data does not survive a restart |

**Key idea:** with stdio, a server is a **child process of its client**. There is no port and no
address to connect to, so a client can't "join" a server you started in another terminal; it
starts its own. Inspector does exactly that. So a server you run by hand is only a smoke test
("does it start?"), and each process has its own in-memory store.

```text
Terminal:   you ──► server process #1   (store #1)
Inspector:  Inspector ──► server process #2   (store #2)   ← the one you test
```

**Files:** none changed.

**Used by:** Inspector testing (1.17–1.22) uses the same launch command.

**To change:**
- Several clients sharing one server and one store needs a network transport (HTTP), not stdio.
- Data that survives a restart needs real storage (PostgreSQL, later phase).

---

## Steps 1.17–1.22 — Test with MCP Inspector ✅

**Goal:** use a real, independent MCP client (MCP Inspector) to discover and call the four tools.

**What we did:** no new code. Started Inspector and used its web UI.

**How to start it** (from the repo root, macOS):

```bash
npx @modelcontextprotocol/inspector .venv/bin/python -m expense_tracker
```

Everything after `inspector` is the command Inspector uses to launch **its own copy** of the
server over stdio. It prints a link (`http://127.0.0.1:6274?MCP_INSPECTOR_API_TOKEN=...`) to
open in the browser. Stop it with Ctrl+C in that terminal.

There is also a no-browser mode, handy for a quick check:
`npx @modelcontextprotocol/inspector --cli .venv/bin/python -m expense_tracker --method tools/list`
(each `--cli` run starts a new server, so data doesn't carry over between runs).

**Where the UI comes from:** Inspector is a ready-made web app from the MCP project, downloaded
by `npx`. We wrote no frontend. Everything specific on screen came from our server's replies:

| On screen | Source |
|---|---|
| title `expense-mcp-server` | `SERVER_NAME`, in the `initialize` reply |
| `Tools (4)` and their names | the four `register_*_tool` calls, in the `tools/list` reply |
| field help text, e.g. "Amount spent; must be greater than 0" | descriptions on the schema types |
| number box / dropdowns / red `*` | the JSON Schema: number type, enums, `required` list |

**Verified** in Inspector (web UI v2.13.0 shown in its footer):

| Step | Action | Result |
|---|---|---|
| 1.17 | connect over STDIO | connected; `initialize` OK |
| 1.18 | Tools tab | 4 tools listed with descriptions and generated input forms |
| 1.19 | `add_expense` (23, TRAVEL, "weg", CASH, 01-12-2026) | expense created with id `22ee6148-…` |
| 1.20 | `get_expenses` | `count: 1`; `expense_date` `01-12-2026`; `created_at` `2026-12-01T06:37:11Z` (UTC = 12:07 IST) |
| 1.21 | `update_expense` with that id, then `get_expenses` | worked (reported by the user) |
| 1.22 | `delete_expense` with that id, then `get_expenses` | worked (reported by the user) |

Also confirmed from the command line: `--cli ... --method tools/list` returns all four tools with
their full schemas.

**Noticed:**

- A tool result shows the same data twice: **Results** is the text form (`content`), for LLMs and
  text-only clients; **Structured Output** is real JSON (`structuredContent`), for programs. The
  SDK builds both from the object the tool returns.
- Prompts and Resources tabs are empty: we expose tools only.

**Key idea:** a server describes its tools well enough (`tools/list` + JSON Schema) that a client
it has never seen can build a working form, with no code shared between them. An LLM host uses
that same description to decide how to call the tools.

**Files:** none changed.

**Used by:** Part 10 (failure testing) uses the same Inspector session.

**To change:**
- Inspector shows whatever the server reports, so to change a label, help text or dropdown, edit
  the tool's description or the schema types and reconnect.

---

## Part 10 — Failure testing ✅

**Goal:** send wrong input on purpose and confirm two things each time: the client gets a clear
error, and the server keeps running.

**What we did:** no new code. The user tried six bad inputs in MCP Inspector; the full list was
also run against the real server process over stdio to record the exact messages.

**Verified:**

| Bad input | Error returned | Caught by | Inspector |
|---|---|---|---|
| amount `-100` | `amount: Input should be greater than 0` | schema | ✅ user |
| amount `0` | `amount: Input should be greater than 0` | schema | ✅ user |
| date `2026-11-29` (ISO order) | `expense_date: Date must be a real date in DD-MM-YYYY format` | schema | ✅ user |
| date `01-01-2099` | `Expense date 01-01-2099 is in the future (today is 01-12-2026)` | service | ✅ user |
| delete id `abc` | `id: Input should be a valid UUID` | schema | ✅ user |
| delete unknown UUID | `Expense not found: <id>` | service | ✅ user |
| `get_expenses` afterwards | works: the server survived | | ✅ user |
| category `PIZZA` | `category: Input should be 'FOOD', 'TRAVEL', 'SHOPPING', 'BILLS' or 'OTHER'` | schema | stdio script |
| description missing | `description: Field required` | schema | stdio script |
| date `31-02-2026` (impossible) | `expense_date: Date must be a real date in DD-MM-YYYY format` | schema | stdio script |
| update with only an id | `Provide at least one field to update` | schema | stdio script |
| update unknown UUID | `Expense not found: <id>` | service | stdio script |
| `get_expenses` on an empty store | `{"expenses": [], "count": 0}`, not an error | | stdio script |
| add an expense, restart the server | count `0`: data is gone | | stdio script |

Every error came back as a normal tool result with `is_error=true`; none stopped the server.
Invalid category and missing description can't be typed into Inspector's form (dropdown, required
field), which is why those were sent by script.

**Key idea:** there are two lines of defence, and they answer different questions.

| Layer | Question | Example |
|---|---|---|
| Schema (types, checked by the SDK before the tool runs) | Is this input well-formed? | amount > 0, real date, valid UUID |
| Service (business rules) | Is this request allowed right now? | date not in the future, expense exists |

A tool error is an *answer*, not a crash: the client (or an LLM) reads the message and can fix the
input and try again.

**Files:** none changed.

**Used by:** nothing directly; Phase 2's LLM relies on these error messages to correct itself.

**To change:**
- Wording of a schema error: adjust the type in `schemas/expense_schema.py` (Step 1.6).
- Wording of a business-rule error: the exception classes in `services/expense_service.py` (Step 1.8).

---

## Parts 11–12 — Acceptance checklist and concept questions ⏭ skipped

Skipped at the user's request (01-12-2026) to move on to real LLM calls. Nothing was to be built
in these parts; the checklist items were already proven in Steps 1.13–1.22 and Part 10. The
concept questions are listed in HANDOFF.md if wanted later.

---

# Phase 2 — MCP client + LLM

**Goal:** our own Python program that connects to the expense server, discovers its tools and
lets an LLM choose and call them from plain sentences ("I spent 850 on dinner yesterday").

**Decisions:**

| Decision | Choice | Why |
|---|---|---|
| LLM | A small model run **locally** with Hugging Face's `mlx-lm` library (Qwen3 4B, 2.28 GB) | Free and private. The hosted service was tried first but free accounts have no credit (Step 2.2) |
| Token | Only for the optional hosted provider: fine-grained, inference only; in a git-ignored `.env` as `HF_TOKEN` | Least access; never in code, chat or git. The local model needs no token |
| Storage | Still in-memory | The LLM doesn't need a database; PostgreSQL (Docker) comes after |

---

## Step 2.1 — MCP client that lists and calls the tools ✅

**Goal:** our own program that does what Inspector did: start the server, ask what tools it has,
and call them. No LLM yet.

**What we did:** a new package `src/expense_client/`, separate from the server package. It never
imports `expense_tracker`; everything it knows about the tools it learns over the protocol.

- **`connection.py`**
  - `expense_server_parameters()` builds the launch recipe: command `sys.executable` (the Python
    running the client, so no hard-coded path) with arguments `-m expense_tracker`.
  - `connect_to_expense_server()` returns `mcp.Client(...)` for use with `async with`. Entering
    the block starts the server process and does the handshake; leaving it stops the server.
  - `SERVER_ENV_VARS = ("EXPENSE_TIMEZONE",)`: the only extra environment variables passed on
    to the server.
- **`demo_tools.py`** (`python -m expense_client.demo_tools`): prints the server's name, version
  and instructions, lists the tools with their arguments, then runs add → get → update → a bad
  add → delete → get.
- **`pyproject.toml`:** added `src/expense_client` to the packages (then `pip install -e .`).

**The three things a client does:**

| Client action | Protocol message | In code |
|---|---|---|
| Connect | `initialize` | `async with connect_to_expense_server() as client:` |
| Discover | `tools/list` | `await client.list_tools()` |
| Use | `tools/call` | `await client.call_tool("add_expense", {...})` |

**Verified** by running `.venv/bin/python -m expense_client.demo_tools`:

| Check | Result |
|---|---|
| connect | `Connected to: expense-mcp-server 1.0.0`; instructions printed |
| discover | 4 tools; arguments read from the schema, optional ones marked `?` (e.g. `update_expense(id, amount?, ...)`) |
| add → get → update | expense created, listed, amount changed 850 → 950; same id |
| add with amount `-5` | comes back as a result with `is_error=True` and the validation message; no exception in the client |
| delete → get | `deleted: true`; list empty |
| after the block | server prints `Client disconnected. Stopped.` |
| environment passed to the server | only `HOME`, `LOGNAME`, `PATH`, `SHELL`, `USER` (+ `EXPENSE_TIMEZONE` when set); a test variable `SECRET_DEMO` was **not** passed |
| `EXPENSE_TIMEZONE=Mars/Olympus` | reaches the server, which refuses to start with its clear message |

**Found while testing:**

- When the server fails to start, the client currently shows a long traceback ending in
  `MCPError: Connection closed`. The server's own one-line reason is printed just above it.
  Acceptable for a demo; the chat program (Step 2.5) should catch this and show one clean line.
- The server's stderr lines appear in the client's terminal, because a child process shares
  the parent's stderr by default.

**Key idea:** the client has no built-in knowledge of the server. Tool names, descriptions and
argument rules all arrive in the `tools/list` reply. That is why the same client code could talk
to any MCP server, and why an LLM can be handed that list and work out what to call.

**Files:** `src/expense_client/__init__.py`, `src/expense_client/connection.py`,
`src/expense_client/demo_tools.py`, `pyproject.toml`.

**Used by:** every later Phase 2 step connects through `connect_to_expense_server()`.

**To change:**
- Different server or launch command: edit `expense_server_parameters()`.
- Server needs another setting from the environment: add its name to `SERVER_ENV_VARS`.

---

## Step 2.2 — First LLM call ✅

**Goal:** get one answer from an LLM, called from our own Python code. No MCP, no tools.

**How we got to a local model** (three attempts, kept here because each taught something):

| Attempt | Result |
|---|---|
| Hosted Hugging Face model with the user's token | `403`: the token lacked the "Make calls to Inference Providers" permission (fixed), then `402`: **free accounts get no monthly credits** |
| Ollama (local) | `brew install ollama` fails on macOS 14 (no prebuilt package; source build needs full Xcode). Not installed |
| **`mlx-lm`** (Hugging Face/Apple Python library, `pip install`) | **works**: runs a model downloaded from huggingface.co on the M2 |

Hugging Face is two things: a paid **hosted service**, and free **libraries + model downloads**
that run on your own machine. We use the second.

**What we did** (all in `src/expense_client/`):

- **`settings.py`** — `load_llm_settings()` returns `LLMSettings(provider, model, base_url, token)`.
  - `EXPENSE_LLM_PROVIDER=local` (default): address `http://localhost:8080/v1`, model
    `mlx-community/Qwen3-4B-Instruct-2507-4bit` (Qwen3, 4 billion parameters, compressed to
    2.28 GB, Apache-2.0). No token; the secrets file is not read at all.
  - `EXPENSE_LLM_PROVIDER=huggingface`: hosted, needs `HF_TOKEN` and account credit.
  - `EXPENSE_LLM_MODEL` overrides the model. The local address must be `https`, or `http` on
    this computer only.
- **`local_model.py`** (`python -m expense_client.local_model`) starts `mlx-lm`'s model server
  on `127.0.0.1:8080` with web-page access restricted. Leave it running in its own terminal.
- **`llm.py`** — `create_llm_client(settings)` and `chat(client, settings, messages)`. The same
  code talks to either provider because both use the "chat completions" format. Failures
  become one plain sentence (`LLMError`); the raw server response is never shown.
- **`demo_llm.py`** (`python -m expense_client.demo_llm ["question"]`) sends one question and
  prints the answer and token counts.
- **`pyproject.toml`:** dependencies `huggingface_hub`, `python-dotenv`, and `mlx-lm` (Apple
  silicon only).

**Three programs now:**

```text
our client ──(MCP, stdio)────────────►  expense MCP server   (the tools)
    │
    └──────(chat completions, HTTP)──►  local model server   (the LLM)
```

The LLM and the MCP server never talk to each other; our client sits between them.

**Verified:**

| Check | Result |
|---|---|
| first question ("what is MCP?"), includes loading the model | answered in 4.7 s; `22 in + 35 out = 57` tokens |
| second question, model already loaded | 7.8 s for a 186-token answer |
| "I spent 850 rupees on dinner yesterday by UPI. Please record it." | the model only *describes* how to record it and suggests a spreadsheet: it has no way to reach our server yet |
| model server not running | `Could not reach the local model server ... Start it in another terminal with: ...`, exit 1 |
| unknown provider / unencrypted remote address / hosted without token | each rejected with a clear message |
| hosted provider with a fake token | `Hugging Face rejected the token (401)` |
| preview for Step 2.3: same sentence **with** the `add_expense` tool description attached | the model asked for `add_expense` with amount 850, FOOD, "Dinner", UPI in 3.6 s, **but with the wrong date** (`11-01-2026` instead of `30-11-2026`) |

**Found while testing:**

- **The small model is bad at date arithmetic.** Told "today is 01-12-2026", it turned
  "yesterday" into `11-01-2026`. Later steps must not rely on it to work out dates: give it
  today's and yesterday's dates explicitly, and let the server's validation catch the rest.
- The model download took about 10 minutes; it is stored once in `~/.cache/huggingface/hub`.
- Memory: about 32% of system memory was free with the model loaded (8 GB Mac). Keep Docker
  Desktop closed while the model runs.
- On this Mac Claude is not allowed to run code that reads the token file, so the hosted
  provider can only be run by the user.

**Key idea:** an LLM by itself only produces text. Asked to record an expense, it can talk about
recording but cannot do it. Tools are what turn its text into actions, which is the next step.

**Files:** `src/expense_client/settings.py`, `llm.py`, `local_model.py`, `demo_llm.py`, `pyproject.toml`.

**Used by:** Steps 2.3–2.5 all call `chat()`.

**To change:**
- Different local model: set `EXPENSE_LLM_MODEL` to another `mlx-community/...` name (it must
  support tool calling), in the terminal that starts the model server **and** the one running the client.
- Hosted instead of local: `EXPENSE_LLM_PROVIDER=huggingface` (after adding account credit).

---

## Step 2.3 — Give the LLM our tools ✅

**Goal:** hand the LLM the server's real tool list together with a sentence, and see it answer
"call `add_expense` with these arguments". The request is only printed; nothing is run yet.

**What we did** (all in `src/expense_client/`):

- **`tool_format.py`** — `mcp_tools_to_llm_tools(tools)` re-wraps each MCP tool for the LLM:

  | MCP (`tools/list`) | LLM API |
  |---|---|
  | `name` | `function.name` |
  | `description` | `function.description` |
  | `input_schema` | `function.parameters` |

  It also writes out `$ref` shortcuts in the schema (Pydantic stores the category list once
  under `$defs`), so the allowed values sit directly on the field where a small model can't miss
  them. The original schema object is not modified.
- **`llm.py`** — `chat()` gained a `tools` argument, and now uses `temperature=0` (always the
  most likely answer: consistency over creativity for picking tools).
- **`prompts.py`** — `build_system_message()`: the standing instructions sent before the user's
  sentence. Contains routing rules (which tool for which kind of request) and today, yesterday
  and the day before as ready-made dates in the user's time zone.
- **`demo_tool_choice.py`** (`python -m expense_client.demo_tool_choice ["sentence"]`): gets the
  tools from the server over MCP, sends them with the sentence, prints the LLM's decision.

**What comes back from the LLM** is one of two things:

| Reply | Meaning |
|---|---|
| `message.tool_calls` = `[{name, arguments}]` | "please run this tool"; `arguments` is JSON **text** written by the model |
| `message.content` = text | a normal answer, or a question back to the user |

**Verified** with the local model (final wording of the system message):

| Sentence | LLM's decision |
|---|---|
| I spent 850 rupees on dinner yesterday, paid by UPI. | `add_expense` 850, FOOD, "Dinner", UPI, `30-11-2026` |
| Bought groceries for 430 cash the day before yesterday | `add_expense` 430, FOOD, "Groceries", CASH, `29-11-2026` |
| Paid 1200 by card for an Uber to the airport today | `add_expense` 1200, TRAVEL, CARD, `01-12-2026` |
| Electricity bill 2300 paid through UPI | `add_expense` 2300, BILLS, UPI, today |
| Show me all my expenses / How much did I spend on food? | `get_expenses` |
| Delete my dinner expense / Change the dinner amount to 950 | `get_expenses` first (to find the id) |
| Hello, what can you do? | answers in words, no tool |
| I spent some money on shoes | asks for the missing details, no tool |

Other checks: about 5 s per sentence, of which ~1,200 tokens are the tool descriptions sent
every time; an empty sentence is rejected before anything is sent; after the demo the server's
store is still empty (count 0), so nothing was run.

**Found while testing: the wording of the system message decides whether a small model works.**

| System message | Correct out of 10 |
|---|---|
| First draft: general role + dates + the server's instructions text | wrong on two of the first three tried: "I spent 850 on dinner yesterday" and the groceries sentence both got `get_expenses` |
| Routing rules ("spent/paid/bought → `add_expense` right away") | 9 (asked the user for an id on delete) |
| Routing rules + the server's instructions text appended | 8 (the extra text made it worse) |
| Routing rules + "your FIRST step is always `get_expenses` … never ask the user for an id" | **10** (used) |

Consequences:
- The server's `instructions` text is **not** passed to this model, although that is the usual
  thing to do. It repeats the rules in other words and lowered the score. Explained in `prompts.py`.
- With the dates supplied ready-made, the date mistakes from Step 2.2 disappeared.
- Ten sentences is a small test. Expect other phrasings to go wrong sometimes; the server's
  validation remains the safety net.

**Key idea:** the LLM never runs a tool. It only produces a *request*, as data: a tool name and
arguments. The program around it decides whether to carry that request out. That separation is
where all control (checking, confirming, refusing) lives.

**Files:** `src/expense_client/tool_format.py`, `prompts.py`, `demo_tool_choice.py`, `llm.py`.

**Used by:** Step 2.4 runs the requested tool; Step 2.5 reuses the system message and tool list.

**To change:**
- Model picks the wrong tool for some phrasing: adjust the routing rules in `prompts.py`, and
  re-test several sentences, not only the one that failed.
- New tool on the server: nothing to do here; it is converted and offered automatically (add a
  routing rule only if the model doesn't pick it up).

---

## Step 2.4 — Run the tool the LLM asked for ✅

**Goal:** complete the loop. A sentence goes in; the LLM chooses a tool; we run it on the MCP
server; the LLM reads the result and answers. After this step a sentence really records an expense.

**What we did** (in `src/expense_client/`):

- **`agent.py`** — class `ExpenseAgent`, holding the LLM client, the connected MCP server, the
  tool list and the conversation (`messages`). `await agent.ask(sentence)` runs the loop:

  ```text
  1. we → LLM      conversation + tools
  2. LLM → we      "call add_expense {...}"      (a request)
  3. we → server   tools/call add_expense {...}  (we run it)
  4. server → we   the result
  5. we → LLM      conversation + that result
  6. LLM → we      plain text = final answer     (or another request: back to 3)
  ```

  The conversation grows by one message per step: `user` → `assistant` (with `tool_calls`) →
  `tool` (the result, linked by `tool_call_id`) → `assistant` (text). The whole list is sent
  each time, because the model has no memory.
- **Checks before any tool runs** (`_run_tool_call`); the LLM's output is treated as untrusted:
  1. the tool name must be one the server listed;
  2. the arguments must be valid JSON, an object, and under 4,000 characters;
  3. a tool the server marked `destructive_hint` (update, delete) needs a "y" from the human;
  4. the server then validates the arguments again, as in Phase 1.
  A failed check is returned to the LLM as text, so it can correct itself. At most 5 tool
  rounds per sentence.
- **`demo_agent.py`** (`python -m expense_client.demo_agent ["sentence" ...]`): runs sentences
  as turns of one conversation against one server process, printing every tool call. Asks
  `Allow delete_expense {...}? [y/N]` on the terminal; with no terminal the answer is no.

**Verified** with the local model:

| Sentence(s) | What happened |
|---|---|
| "I spent 850 rupees on dinner yesterday, paid by UPI." | `add_expense` ran; expense created, dated 30-11-2026; LLM confirmed it |
| "Paid 1200 by card for an Uber to the airport today." | `add_expense` ran; TRAVEL, CARD |
| "How much have I spent in total, and on what?" | `get_expenses` ran; LLM answered **₹2050**, listing both (correct) |
| "Change the dinner amount to 950" (approved) | two rounds: `get_expenses`, then `update_expense` with the right id; amount 950 |
| "Delete the shoes expense" (approved) | `delete_expense` with the right id; gone from the server |
| "Delete my dinner expense" with no terminal to ask | not run; LLM told the user it was cancelled; expense still on the server |
| "I will pay 500 for a movie on 25-12-2026 …" | server rejected the future date; LLM explained why and asked for a valid date |
| final server state compared with the LLM's last listing | identical: one expense, Dinner 950 |

The three default sentences took 29 s in total (about 10 s per sentence: two model calls each).

Safety checks, tested with a fake server and fake model:

| Bad request from the "LLM" | Result |
|---|---|
| tool `run_shell` | refused; server never contacted |
| arguments not valid JSON / a list instead of an object / 5,000 characters long | refused; server never contacted |
| `delete_expense`, human says no | not run; approval was asked |
| a model that asks for tools forever | stopped after 5 rounds with a clear message |

**Found while testing:**

- For "Bought shoes for 3000 by card yesterday" the model called `get_expenses` first, then
  `add_expense`. Correct result, one wasted round.
- It filed a movie under TRAVEL instead of OTHER. Small models make such judgement mistakes;
  the server can't catch them because TRAVEL is a valid category.
- `update_expense` asks for approval too, because the server marks it destructive (it
  overwrites). That follows the annotation exactly; whether it is too cautious is a design choice.
- The conversation reached 29 messages after six sentences. It only ever grows, so a long
  session would eventually exceed what the model can read. Not handled yet.

**Key idea:** an "agent" is this loop and nothing more: ask the LLM, run what it requests, show
it the result, repeat until it answers in words. The LLM supplies the understanding, MCP supplies
the abilities, and the program in between holds the control.

**Files:** `src/expense_client/agent.py`, `src/expense_client/demo_agent.py`.

**Used by:** Step 2.5 wraps `ExpenseAgent` in an interactive chat.

**To change:**
- Which tools need permission: the rule is `destructive_hint` in `_run_tool_call`; the hint
  itself is set on the server (`tools/*.py`).
- More or fewer tool rounds: `MAX_TOOL_ROUNDS`.

---

## Step 2.5 — Interactive chat, and asking for missing details ✅

**Goal:** a terminal chat where you type message after message against one server and one
conversation; and when you leave out the amount or how you paid, you are **asked**, never
guessed for.

**Why a chat is needed even with a database later:** the database keeps *expenses* between runs.
The chat keeps the *conversation*: without it the LLM can never ask a question and hear the
answer, and "delete that one" has nothing to refer to.

**What we did** (in `src/expense_client/`):

- **`__main__.py`** (`python -m expense_client`, add `--trace` to see the tool calls): opens the
  server once, then loops: read a line, `agent.ask()`, print the answer. Leave with `exit`,
  `quit`, Ctrl+D or Ctrl+C. A failed model call prints one line and the chat stays open; a
  server that can't start prints one line and exits 1.
- **`grounding.py`** — class `ExpenseGrounding`: before `add_expense` runs, the **amount** and
  the **payment method** must be found in the user's own recent words.
  - Not there → the request is not run and the user gets a fixed question, e.g.
    `How did you pay for "Groceries": UPI, cash or card?`
  - Also tidies what the model wrote: `gpay`/`paytm`/`phonepe` → `UPI`, `cash` → `CASH`,
    `credit card` → `CARD`; and if the user typed exactly one number or named exactly one
    payment method, that is used whatever the model wrote.
  - Once an expense is saved, the user's words are forgotten, so an earlier "by UPI" can't
    excuse a guess for the next expense.
- **`agent.py`** changes:
  - all requests of a round are checked **before any runs**; if one has a missing detail, none
    runs and the user is asked;
  - when the user answers, the conversation is rewound and the original sentence plus the
    answer are sent as **one message** (`"I spent 700 on groceries\\nAdditional detail from me:
    cash"`). A bare "cash" confuses the small model; one complete sentence does not;
  - the same joining happens when the model asked a question in its own words and the reply
    is short (6 words or fewer);
  - the conversation is trimmed to the latest 40 messages, cutting only at the start of a turn.

**Verified** with the local model, whole conversations, comparing what the **server stored**:

| Conversation | Stored | |
|---|---|---|
| "I spent 700 on groceries" | nothing; asked how paid | ✅ |
| … then "cash" | 700 CASH | ✅ |
| "I spent 700 on grocery today and paid 1500 bill electricity" | nothing; asked | ✅ |
| … then "both by upi" | 700 UPI, 1500 UPI | ✅ |
| "Bought a shirt for 1200 yesterday" → "card" | 1200 CARD | ✅ |
| "I spent some money on shoes by card" → "2500" | 2500 CARD | ✅ |
| "Lunch 300 gpay" / "Coffee 150 paytm" / "Movie tickets 600 with my credit card" | 300 UPI / 150 UPI / 600 CARD | ✅ |
| "Dinner 850 by UPI" → "Taxi 400" | only the dinner; asked how the taxi was paid | ✅ |
| … → "cash" → "How much did I spend in total?" | both; answer ₹1,250 | ✅ |
| "I spent 700 on groceries" → "never mind, show me my expenses" | nothing; listed (empty) | ✅ |
| update, delete, total across two expenses, greeting | as expected | ✅ |
| "I spent some money on shoes" → "2500" → "upi" | **nothing**; the model went on asking for a date | ❌ |
| "Lunch 300 cash and coffee 150 gpay" | **nothing**; asked how the coffee was paid although it was said | ❌ |

Chat itself: a session of five typed messages behaved as in the table (ask → answer → saved,
total ₹1,000, delete refused when nobody could approve); bad time zone → one clean line, exit 1;
model unreachable → one clean line and the chat continues; Ctrl+D → `Bye.`

**Found while testing: instructions alone could not make the small model ask.**

| Approach | Result |
|---|---|
| Existing instruction "only ask when a detail is truly missing" | invented CARD/UPI in 4 of 5 sentences with no payment method |
| Stricter wording | still invented it; also sent amount `0` |
| Stricter wording + an example | asked correctly, but lost alias handling |
| + aliases and more examples | broke sentences that had worked ("…paid by UPI" was now asked how it was paid; update/delete stopped looking up the id) |
| **Check in code (`grounding.py`), instructions unchanged** | reliable: the table above |

Every rewording fixed some sentences and broke others. A rule that must always hold belongs in
code, not in a request to the model.

**Known limits:**

- The two ❌ rows: two missing details answered one at a time, and two different payment
  methods in one sentence. In both cases nothing wrong is saved; the user is asked more than needed.
- The check matches words, so "2k" or "two hundred" are not recognised as amounts, and it knows
  only the payment words listed in `PAYMENT_WORDS`.
- `grounding.py` knows about `add_expense` specifically. A new server tool with user-only
  facts would need its own check.
- Category mistakes (movie → TRAVEL) are judgement errors and remain possible.

**Key idea:** let the model do what only a model can (understand a sentence, choose a tool),
and let code enforce what must never go wrong (which facts may be saved, what needs permission).

**Files:** `src/expense_client/__main__.py`, `grounding.py`, `agent.py`, `demo_agent.py`.

**Used by:** this completes Phase 2. PostgreSQL (next) changes only the server's repository.

**To change:**
- More payment words or a new method: `PAYMENT_WORDS` in `grounding.py` (a new method also
  needs the server's `PaymentMethod` enum, Step 1.5).
- Always show tool calls: make `--trace` the default in `__main__.py`.
- Longer memory: `MAX_HISTORY_MESSAGES` in `agent.py`.

---

## Phase 2 complete

| Run | Command |
|---|---|
| The model (own terminal, leave running) | `.venv/bin/python -m expense_client.local_model` |
| The chat | `.venv/bin/python -m expense_client` (`--trace` to see tool calls) |

**Cleanup (01-12-2026):** the four step demos (`demo_tools.py`, `demo_llm.py`,
`demo_tool_choice.py`, `demo_agent.py`) were **deleted** at the user's request once the chat
replaced them. Steps 2.1–2.4 above still describe them as they were when written; their
commands no longer exist. The `[y/N]` permission question moved from `demo_agent.py` into
`__main__.py`. The package is now: `__main__.py`, `agent.py`, `connection.py`, `grounding.py`,
`llm.py`, `local_model.py`, `prompts.py`, `settings.py`, `tool_format.py`.

## Change (01-12-2026) — Description is optional

**Why:** the user asked that an expense can be saved without saying what it was for.

**What changed** (server only; revises Steps 1.5, 1.6, 1.9, 1.11):

- `schemas/expense_schema.py`: the `Description` type lost its `min_length=1`, so it is now 0–200
  characters (still trimmed). `AddExpenseInput.description` defaults to `""`.
- `models/expense.py`: `Expense.description` defaults to `""`. Empty means "none given".
- `tools/add_expense.py`: `description` has the default `""` and moved to the end of the
  parameter list (Python wants parameters with defaults last). The default is what removes it
  from the schema's `required` list. The tool description now says it is optional.
- `tools/update_expense.py`: sending `description: ""` now clears a description.

**Verified** (in-memory MCP client, then the chat):

| Check | Result |
|---|---|
| `tools/list` | `required` = amount, category, payment_method, expense_date |
| add with no description / `""` / spaces only | saved with `description: ""` |
| add with `"  Lunch "` | saved as `Lunch` |
| 201 characters | still rejected |
| update: set `"Tea"`, then clear with `""`, then change only the amount | set, cleared, left as it was |
| add with no amount | still rejected |
| chat: "I spent 300 by cash" | saved, no description, category OTHER, no question asked |
| chat: "Lunch 450 gpay" | saved with description "Lunch" |
| chat: "spent 200" → "upi" | asked how it was paid, then saved without a description |

**Still required from the user:** the amount and how it was paid (`grounding.py`). Category and
date are filled in by the model (date defaults to today).

**Key idea:** in the MCP SDK a tool argument is optional exactly when its Python parameter has a
default value; that single fact drives both the validation and the schema clients see.

---

# Phase 3 — PostgreSQL storage

**Goal:** expenses survive closing the chat. The server's in-memory repository is replaced by a
PostgreSQL one; tools, service, client and LLM stay as they are.

**Decisions:**

| Decision | Choice | Why |
|---|---|---|
| Where PostgreSQL runs | The Homebrew PostgreSQL 17 already installed on this Mac, not Docker | Docker Desktop needs about 2 GB; with the local model that is too tight on 8 GB. The Python code is the same either way |
| Database user | A dedicated login `expense_app`: not a superuser, owns only the `expenses` database | Least privilege. This PostgreSQL also holds unrelated work databases, which the app must never be able to change |
| Password | None for local development | This installation trusts connections from the same machine and listens on localhost only. A password (from an environment variable) becomes necessary the moment the database is on another machine |

**Steps:** 3.1 start PostgreSQL, create the database · 3.2 create the table · 3.3 connect from
Python · 3.4 PostgreSQL repository · 3.5 switch the server to it · 3.6 test through the chat.

---

## Step 3.1 — Start PostgreSQL and create the database ✅

**Goal:** a running PostgreSQL with an empty database for this project, reachable by a
low-privilege user.

**What we did** (no project files changed):

- Started the installed server for this session: `brew services run postgresql@17`. `run`
  starts it now without registering it to start at every login (`start` would do that).
- Found it already contains **eleven other databases** (work projects: `ckyc_*`, `kyc_gateway_*`
  and others) and two superusers (`postgres`, `nishiththakker`). None of them was touched.
- As the superuser `postgres`, created:

  ```sql
  CREATE ROLE expense_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
  CREATE DATABASE expenses OWNER expense_app ENCODING 'UTF8';
  REVOKE CONNECT ON DATABASE expenses FROM PUBLIC;
  ```

**Words:** one PostgreSQL *server* holds many *databases*; each database holds *tables*; a
*role* is a login. Ours: server on `localhost:5432` → database `expenses` → (tables come in 3.2).

**Verified:**

| Check | Result |
|---|---|
| `pg_isready` | `accepting connections` |
| `psql -U expense_app -d expenses` | connected: user `expense_app`, superuser `off`, server 17.6 |
| over TCP: `psql "postgresql://expense_app@localhost:5432/expenses"` | connected; encoding UTF8 |
| `CREATE DATABASE` as `expense_app` | `permission denied to create database` |
| tables in `expenses` | 0 |
| other databases | all eleven still listed, unchanged |

**Found:**

- There is no database role named after the macOS user, so a bare `psql` fails with
  `role "vishaltripathi" does not exist`. Always name the user: `-U expense_app` (or `-U postgres`
  for admin work).
- The server's time zone setting is `Asia/Kolkata`. It affects only how timestamps are
  *displayed*; `TIMESTAMPTZ` values are stored as exact moments regardless.

**Key idea:** give the application its own login that can do only what the application needs.
If the app (or the LLM driving it) ever misbehaves, the damage stops at its own database.

**Files:** none.

**Used by:** every later Phase 3 step connects as `expense_app` to `expenses`.

**To change / undo:**
- Stop the server: `brew services stop postgresql@17`. Start again: `brew services run postgresql@17`.
- Remove everything from this step: `DROP DATABASE expenses; DROP ROLE expense_app;` (as `postgres`).

---

## Step 3.2 — Create the expenses table ✅

**Goal:** one table in the `expenses` database, with a column per field of an expense and rules
the database enforces by itself.

**What we did:** `db/schema.sql`, applied with
`psql -U expense_app -d expenses -f db/schema.sql`.

| Column | Type | Rule |
|---|---|---|
| `id` | `UUID` | `PRIMARY KEY`: unique, never empty, fast lookup |
| `amount` | `NUMERIC(12,2)` | `NOT NULL`, `CHECK (amount > 0)` |
| `category` | `TEXT` | `NOT NULL`, must be one of the five categories |
| `description` | `TEXT` | `NOT NULL DEFAULT ''`, at most 200 characters |
| `payment_method` | `TEXT` | `NOT NULL`, must be UPI, CASH or CARD |
| `expense_date` | `DATE` | `NOT NULL`; a calendar day, no time or zone |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL`; an exact moment |

Plus an index on `created_at`, because `get_expenses` lists oldest first.

- **`NUMERIC`, not a float**, for money: exact decimal arithmetic.
- **`IF NOT EXISTS`** on both statements, so the file can be run again safely.
- **Named constraints** (`amount_is_positive`, `category_is_known`, ...), so an error message
  says which rule was broken.
- **`''` instead of NULL** for a missing description: the column always holds text, so code
  reading it never has to handle "no value".

**Verified** directly in the database (`psql`), then the test rows were deleted:

| Row | Result |
|---|---|
| valid row (850, FOOD, Dinner, UPI, 2026-11-29) | stored: `850.00`, date `2026-11-29` |
| no description given | stored with `''` |
| amount `0` / `-5` | `violates check constraint "amount_is_positive"` |
| category `PIZZA` | `violates check constraint "category_is_known"` |
| payment method `CHEQUE` | `violates check constraint "payment_method_is_known"` |
| description of 201 characters | `violates check constraint "description_is_short"` |
| date `2026-02-31` | `date/time field value out of range` |
| amount missing | `violates not-null constraint` |
| same id twice | `duplicate key value violates unique constraint "expenses_pkey"` |
| id `abc` | `invalid input syntax for type uuid` |
| `created_at` given as `2026-12-01 00:30 +05:30` | same moment reads as `2026-11-30 19:00` in UTC |
| running `schema.sql` a second time | no error, nothing changed |
| rows left afterwards | 0 |

**Found:**

- **The database rounds silently:** amount `10.999` was stored as `11.00`. Python currently
  accepts any positive number, so the two layers disagree on precision. To settle in Step 3.4:
  round in the repository, or limit amounts to two decimals in the schema.
- **The enum lists now exist in two places** (Python enums and the CHECK constraints). Adding a
  category means changing both, plus a database migration for existing tables.
- The `created_at` row shows the Phase 1 decision at work: 00:30 on 1 December in India is still
  30 November in UTC. The stored moment is the same; only the display differs.

**Key idea:** validation in the application protects the user (early, friendly messages);
constraints in the database protect the data (no program, script or mistake can store a bad row).

**Files:** `db/schema.sql`.

**Used by:** the PostgreSQL repository (3.4) reads and writes this table.

**To change:**
- New column or rule on an existing table: `IF NOT EXISTS` will *not* apply it. Write an
  `ALTER TABLE` statement (a migration) and run it once.
- Start over while learning: `DROP TABLE expenses;` then apply `schema.sql` again.

---

## Step 3.3 — Connect from Python ✅

**Goal:** our Python code can open a connection to the database, with the address coming from
a setting and clear messages when something is wrong.

**What we did:**

- **`pyproject.toml`:** new dependency `psycopg[binary]` (installed 3.3.9), the PostgreSQL
  *driver*: the library that speaks the database's network protocol.
- **`src/expense_tracker/database.py`:**
  - `get_database_url()` reads `EXPENSE_DATABASE_URL` and checks it. Missing, unreadable, or
    pointing at another machine without encryption (`sslmode`) → `DatabaseConfigError`.
  - `connect()` opens a connection (5-second timeout). Failure → `DatabaseUnavailableError`
    with our own sentence, never the driver's raw text.
  - `describe_target(url)` gives a printable "database X on host:port as user" with **no password**.
  - `python -m expense_tracker.database` is a connection check: prints the server version, user,
    database and how many rows the table holds.

**The connection URL:**

```text
postgresql://expense_app@localhost:5432/expenses
             └── user ──┘ └─ host ─┘└port┘└ database ┘
```

For this project locally: `export EXPENSE_DATABASE_URL=postgresql://expense_app@localhost:5432/expenses`

**Verified:**

| Check | Result |
|---|---|
| good URL | `Connected: PostgreSQL 17.6 (Homebrew), user 'expense_app', database 'expenses'` / `Table 'expenses' exists and holds 0 row(s).` |
| variable not set | clear message with an example URL; exit 1 |
| wrong port / unknown user / unknown database | `Could not connect to database … on …:… as …`; exit 1 |
| URL containing a password, connection fails | the password does **not** appear in the output |
| another machine, no `sslmode` | refused: `points to another machine without encryption` |
| unreadable URL | `is not a valid PostgreSQL connection URL` (the value is not echoed) |
| two inserts in one `with connect()` block, the second breaks a rule | **neither** is stored |
| one insert in a block that finishes | stored |
| `description = %s` given the text `x'; DROP TABLE expenses; --` | treated as plain text; 0 matches; table intact |

**Two ideas this step introduces:**

- **Transaction:** everything done inside one `with connect() as connection:` block succeeds
  together or not at all. If the block ends normally the changes are *committed* (made
  permanent); if it raises they are *rolled back* (undone). No half-finished state is ever stored.
- **Parameters (`%s`):** values are sent to the database separately from the SQL text, so a value
  can never be mistaken for a command. This is what prevents SQL injection. SQL is never built
  by gluing strings together.

**Key idea:** configuration comes from the environment, not the code. The same program can then
point at a local, test or real database, and no address or password is ever committed.

**Files:** `src/expense_tracker/database.py`, `pyproject.toml`.

**Used by:** the PostgreSQL repository (3.4) calls `connect()` for every operation.

**To change:**
- Different database: change `EXPENSE_DATABASE_URL`. A database on another machine needs a
  password in the URL and `?sslmode=verify-full`.
- Many requests at once later: replace "one connection per operation" with a connection pool
  (`psycopg_pool`) inside `connect()`.

---

## Step 3.4 — PostgreSQL repository ✅

**Goal:** a second repository that stores expenses in PostgreSQL, interchangeable with the
in-memory one, tested by itself before the server uses it.

**What we did:**

- **`repositories/postgres_expense_repository.py`** — class `PostgresExpenseRepository` with the
  same five methods, same arguments, same return values:

  | Method | In memory | PostgreSQL |
  |---|---|---|
  | `create(data)` | put in a dict | `INSERT … RETURNING …` |
  | `find_all()` | the dict's values | `SELECT … ORDER BY created_at, id` |
  | `find_by_id(id)` | dict lookup | `SELECT … WHERE id = %s` |
  | `update(id, changes)` | replace the dict entry | `UPDATE … SET … WHERE id = %s RETURNING …` |
  | `delete(id)` | remove from the dict | `DELETE … WHERE id = %s`, then `rowcount` |

  - Every value is a `%s` parameter. Nothing is glued into SQL text.
  - `update` builds its `SET` list only from `_UPDATABLE_COLUMNS`, a fixed allow-list in our
    code. `id` and `created_at` are not on it, so they can't be changed.
  - `_to_expense(row)` converts a row to the model: `Decimal` → `float`, `UUID` → text,
    `created_at` → UTC.
  - One connection and one transaction per method.
- **`schemas/expense_schema.py`** — `Amount` now rounds to two decimals on the way in
  (`10.999` → `11.0`; `0.004` → rejected as below 0.01). This settles the Step 3.2 finding: both
  storages now agree, because the rounding happens before either sees the value.

**Verified** by running one test battery against **both** repositories and comparing results:

| Check | PostgreSQL | Same as in-memory |
|---|---|---|
| create returns the stored expense (UTC `created_at`, 36-character id) | ✅ | ✅ |
| no description; amount 10.999 | `''`, `11.0` | ✅ |
| `find_all` is oldest first | ✅ | ✅ |
| `find_by_id`: existing / unknown UUID / `"abc"` | expense / `None` / `None` | ✅ |
| partial update keeps other fields, `id`, `created_at` | ✅ | ✅ |
| update of enums and date; clearing the description | ✅ | ✅ |
| update that tries to set `id` and `created_at` | both ignored | ✅ |
| update with no changes / unknown id | unchanged / `None` | ✅ |
| delete: first time, again, garbage id | `True`, `False`, `False` | ✅ |

13 of 13 comparisons identical. PostgreSQL-only checks:

| Check | Result |
|---|---|
| description `x'); DROP TABLE expenses; --` | stored as that exact text; table intact |
| update with a key `amount = 0; DROP TABLE expenses; --` | key ignored (not on the allow-list) |
| update to category `PIZZA`, bypassing the schema | the database's own CHECK refuses it |
| a second repository object reads what the first wrote | ✅ (the data lives in the database, not the object) |
| rows left after the tests | 0 |
| server tools (still in-memory) with the rounding rule | add 10.999 → 11.0; 0.001 rejected |

**Found:**

- Python rounds `5.555` to `5.55`, not `5.56`: a float can't hold 5.555 exactly. Harmless here,
  and the reason real money code uses `Decimal` end to end. The model still uses `float`.
- A database failure inside a method raises a `psycopg` error. Through the tools, the client
  would see only the generic "Error executing tool …", which is safe but not helpful. To
  improve in Step 3.5.

**Key idea:** the two classes share an *interface* (the same methods with the same meaning).
Code that depends only on the interface, here the service, works with either. That is why
changing where data is stored will not touch the tools, the service or the client.

**Files:** `src/expense_tracker/repositories/postgres_expense_repository.py`,
`src/expense_tracker/schemas/expense_schema.py`.

**Used by:** Step 3.5 hands this repository to the service.

**To change:**
- New column: add it to `db/schema.sql` (as an `ALTER TABLE` for an existing table), to
  `_COLUMNS`, `_to_expense`, the `INSERT`, and `_UPDATABLE_COLUMNS` if it may be edited.
- Queries that filter or total (e.g. by month): add a method here and to the in-memory class.

---

## Step 3.5 — Switch the server to PostgreSQL ✅

**Goal:** the server stores expenses in PostgreSQL when told to, chosen by a setting and not by
editing code; and a database problem produces a clear message, at startup or in mid-session.

**The switch is one setting:**

| `EXPENSE_DATABASE_URL` | Storage |
|---|---|
| set | PostgreSQL: expenses are kept |
| not set | memory: expenses are lost when the server stops (as before) |

(One variable instead of the planned separate `EXPENSE_STORAGE`: giving the address is already
the decision.) The server prints which one it uses at startup:
`[expense-mcp-server] Storage: PostgreSQL (database 'expenses' on localhost:5432 as 'expense_app')`.

**What we did:**

- **`repositories/base.py`** (new)
  - `ExpenseStore`: a `Protocol` listing the methods every storage must have. A checklist, not a
    parent class: both repositories fit it without inheriting anything.
  - `StorageError`: "the storage failed for a technical reason".
  - `create_expense_store()`: builds the storage chosen by the setting. For PostgreSQL it
    connects and checks the table exists **at startup**.
- **`repositories/postgres_expense_repository.py`**: every method is wrapped by
  `@_storage_errors`, turning any database failure into `StorageError` and logging only the
  error type and code to stderr (not the values, which are user data). Added `check_ready()`,
  `describe()`, `persistent = True`.
- **`repositories/expense_repository.py`**: `describe()`, `persistent = False`; the module-level
  instance is gone (the service now builds its storage).
- **`services/expense_service.py`**: takes any `ExpenseStore`; repository calls run inside
  `with _storage():`, which turns `StorageError` into `StorageUnavailableError`, an
  `ExpenseError` with a message for the user. The service still imports nothing from the driver.
- **`tools/get_expenses.py`**: now also converts `ExpenseError` to `ToolError`. It had no error
  handling because reading from memory could not fail; reading from a database can.
- **`server/mcp_server.py`**: the instructions' "data is kept in memory only" line is added only
  when that is true.
- **`__main__.py`**: logs the storage line; a database that can't be reached at startup gives
  one line and exit 1.
- **`expense_client/connection.py`**: `EXPENSE_DATABASE_URL` added to `SERVER_ENV_VARS`, the
  allow-list of variables the client passes to the server it launches. Without this the server
  would never receive the setting.

**How an error travels up the layers:**

```text
psycopg.OperationalError        database driver          (technical, may hold details)
   → StorageError               repository               "storage failed"
   → StorageUnavailableError    service (ExpenseError)   message for the user
   → ToolError                  tool                     is_error=True in the MCP result
```

Each layer translates the error into its own terms, so no layer has to know the one below it.

**Verified:**

| Check | Result |
|---|---|
| setting absent | `Storage: in memory (…)` |
| setting present | `Storage: PostgreSQL (database 'expenses' on localhost:5432 as 'expense_app')` |
| wrong port at startup | `Could not start: Could not connect to database …`; server does not start |
| table missing (stand-in connection) | `Connected, but the table 'expenses' does not exist. Create it with: …` |
| **server process A adds an expense; a new process B lists it** | count 1, "Dinner": it survived the restart |
| process B updates the amount; a new process C reads it | 950.0 |
| process C deletes it, deletes again | deleted; then `Expense not found` |
| future date / negative amount with PostgreSQL | still refused, same messages as before |
| memory mode: add, restart, list | count 0, as before |
| the client passes the setting to the server | yes |
| database fails mid-session (a connection that raises, with a fake password in its text) | all four tools return `The expense storage is not available right now, so nothing was changed. Please try again in a moment.`; the fake password appears nowhere in the reply; the server keeps answering |
| rows left afterwards | 0 |

**Found while testing:**

- `get_expenses` returned the bare `Error executing tool get_expenses` on a database failure
  while the other three tools gave the clear message. Cause: it was the one tool with no
  `except ExpenseError`. Fixed and re-tested.
- I could not test "table missing" with a real second database: creating and dropping a scratch
  database was blocked by a command hook on this Mac, so that check uses a stand-in connection.
- The SDK logs a full traceback to stderr for unexpected tool errors, including the driver's
  own error text. That stays on the server side (it is not sent to the client), but with a
  real password in a connection error it would reach the server's log.

**Key idea:** the storage changed and the tools, the business rules, the client and the LLM
did not. The service depends on a list of methods, not on a particular class, so anything
providing those methods can be plugged in.

**Files:** `src/expense_tracker/repositories/base.py`, `postgres_expense_repository.py`,
`expense_repository.py`, `services/expense_service.py`, `tools/get_expenses.py`,
`server/mcp_server.py`, `__main__.py`, `src/expense_client/connection.py`,
`src/expense_client/__main__.py`, `README.md`.

**Used by:** Step 3.6 (the chat with PostgreSQL behind it).

**To change:**
- Use PostgreSQL: `export EXPENSE_DATABASE_URL=postgresql://expense_app@localhost:5432/expenses`
  in the terminal that starts the chat (or the server). Back to memory: `unset EXPENSE_DATABASE_URL`.
- A third storage (a file, SQLite): write a class with the `ExpenseStore` methods and add a
  branch in `create_expense_store()`.

---

## Fix (01-12-2026) — Descriptions were being saved empty

**Found by the user** while testing the chat against PostgreSQL: rows were saved, but every
`description` was `''`, even for "I spent 450 on lunch today by UPI".

**Cause:** when the description became optional, its field text was changed to start with
"Optional. … Leave out if unknown." The LLM reads that text, and the small model then skipped
the field every time. Reproduced with 7 sentences: 7 of 7 saved with an empty description.

**Fix:**
- `schemas/expense_schema.py`: the field text now says to fill it in from the user's words
  whenever they say what the expense was for, and to use an empty string only with no hint.
- `expense_client/grounding.py`: a description that is only a payment word ("Gpay", "Cash") is
  blanked, since the model writes that when there is nothing to describe.

**Verified** (memory mode, same 7 sentences): lunch, electricity bill, book, auto to office and
Uber to the airport all saved with the right description.

**Still imperfect (small-model behaviour, not fixed):**
- "spent 75 gpay" was saved with the description `spent`.
- "Movie tickets 600 with my credit card" was once not saved: the model sent the category
  `ENTERTAINMENT`, the server rejected it, and the model told the user instead of retrying
  with `OTHER`.

**Key idea:** every word in a tool's schema is an instruction to the LLM. Changing a
description is a behaviour change and needs re-testing like code.

---

## Fix (01-12-2026) — The database address is read from the `.env` file

**Found by the user:** expenses "disappeared" three times. Each time the chat had been started
from a terminal without `export EXPENSE_DATABASE_URL=…`, so the server silently used memory.
The user's point was right: whether expenses are saved must not depend on how the chat is started.

**Cause:** an environment variable set with `export` lives only in the terminal window where it
was typed. PostgreSQL in Docker would not have changed this; the app would need the same
setting. The fault was that the one URL was stored nowhere permanent.

**Fix:**
- `expense_tracker/database.py`: `load_env_file()` reads the project's `.env` file at startup and
  fills in `EXPENSE_DATABASE_URL` and `EXPENSE_TIMEZONE` when they are not already set.
  - Only those two keys are taken (an allow-list). Other lines, such as the client's LLM token,
    are not loaded into the server.
  - A real environment variable still wins over the file.
  - `EXPENSE_ENV_FILE` names a different file, or empty for no file (used for testing).
- `expense_tracker/__main__.py` and the `python -m expense_tracker.database` check call it first.
- `expense_client/__main__.py`: the chat's first lines now say `Storage: PostgreSQL. Your
  expenses are saved.` or `Storage: MEMORY ONLY…`, decided from what the **server** reports in
  its instructions, not from the client's own environment.
- `expense_client/connection.py`: `EXPENSE_ENV_FILE` added to the variables passed to the server.

**One-time setup by the user** (Claude cannot touch that file on this Mac):
`echo 'EXPENSE_DATABASE_URL=postgresql://expense_app@localhost:5432/expenses' >> .env`

**Verified** with a separate test file (never the real `.env`):

| Check | Result |
|---|---|
| no `export`, file has the URL | `Storage: PostgreSQL (…)` |
| no `export`, no file | `Storage: in memory (…)` |
| a real variable and the file disagree | the variable wins |
| another line in the file (`SOME_OTHER_SECRET=…`) | not loaded into the server |
| file path that does not exist | memory mode, no crash |
| **chat started with no `export`** adds an expense; a second new chat lists it | saved, and shown by the second chat |
| chat with neither | says `MEMORY ONLY` and shows the line to add |

**Not verified by Claude:** reading the user's real `.env`. The user has to add the line and run
the chat once.

**Key idea:** configuration needs a permanent home. An `export` is fine for a one-off; anything
the program needs every time belongs in a file it reads at startup.

---

## Step 3.6 — Test through the chat ⏳ in progress

**Goal:** with the database address saved in `.env`, add expenses in the chat, leave, open it
again from any terminal and find them still there; and see what the chat says when PostgreSQL
is stopped.

**Done so far:**

| Check | By | Result |
|---|---|---|
| chat with the address exported: three expenses added | user | in the table with descriptions: lunch 300 CASH, phone bill 400 UPI, shirt 500 CARD (saved 17:50) |
| chat started with **no export**, address from a settings file: add, then list from a second new chat | Claude, with a test file | saved, and listed by the second chat |

**Still to do (the user's hands):**

1. Add the line to the real `.env`:
   `echo 'EXPENSE_DATABASE_URL=postgresql://expense_app@localhost:5432/expenses' >> .env`
2. Start the chat from a fresh terminal with no `export`; it must say
   `Storage: PostgreSQL. Your expenses are saved.` and list the three expenses above.
3. Optional: stop PostgreSQL (`brew services stop postgresql@17`), start the chat and read the
   message; start it again with `brew services run postgresql@17`.

When these pass, mark the step ✅ and Phase 3 done.

---

## Where things stand (end of 01-12-2026)

| Phase | State |
|---|---|
| 1. MCP server with four tools | done |
| 2. Chat client with a local LLM | done |
| 3. PostgreSQL storage | built and working; Step 3.6 (the user's final check) is open |

**Suggested next, after 3.6:** "better queries": tools that total and filter in SQL (by month,
by category), so the small LLM no longer does the arithmetic. Then, optionally, HTTP transport,
multi-user auth and A2A.
