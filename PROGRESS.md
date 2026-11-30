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
| 1 | Standalone Expense MCP server (4 tools, stdio, tested with MCP Inspector) | In progress — next: **Step 1.13** |
| 2 | MCP client that discovers and calls the tools | Not started |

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

## Step 1.13 — Create the MCP server ⏳ next

**Goal:** `server/mcp_server.py`: create the one `MCPServer` (name, version, instructions for
clients) and call the four `register_*_tool` functions.

---

## Remaining Phase 1 steps

| Step | What |
|---|---|
| 1.14 | stdio entry point (`__main__.py`) |
| 1.15–1.16 | Run the server |
| 1.17–1.22 | Test with MCP Inspector |
| 1.P10 | Failure testing |
| 1.P11 | Acceptance checklist |
| 1.P12 | Concept questions |
