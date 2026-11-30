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
| 1 | Standalone Expense MCP server (4 tools, stdio, tested with MCP Inspector) | In progress — next: **Step 1.6** |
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
  | `expense_date` | `date` | must be a real date, e.g. `"2026-11-29"` |
  | `created_at` | `datetime` | set by the repository |

- Enums are `StrEnum`, so they behave like plain strings and appear as `"FOOD"` in JSON.
- The model is **frozen** (read-only). Updates make a new copy, so `id` and `created_at` can't
  be overwritten by accident.
- Field names are snake_case (`payment_method`, `expense_date`), the Python convention. Tool
  arguments and JSON output use the same names.

**Verified:** a valid expense serialises to JSON; `category="PIZZA"` and
`expense_date="2026-13-45"` are rejected; changing a field on an existing expense raises an error.

**Example stored expense (JSON):**
```json
{"id": "exp-001", "amount": 850.0, "category": "FOOD", "description": "Dinner",
 "payment_method": "UPI", "expense_date": "2026-11-29", "created_at": "2026-11-30T17:36:15Z"}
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

## Step 1.6 — Input schemas ⏳ next

**Goal:** Pydantic schemas for `add_expense` and `update_expense` arguments in
`schemas/expense_schema.py`: positive amount, non-empty description, real ISO date, and an
update schema where every field is optional.

---

## Remaining Phase 1 steps

| Step | What |
|---|---|
| 1.7 | In-memory repository |
| 1.8 | Expense service (business rules) |
| 1.9–1.12 | The four MCP tools |
| 1.13–1.14 | Server setup + stdio entry point |
| 1.15–1.16 | Run the server |
| 1.17–1.22 | Test with MCP Inspector |
| 1.P10 | Failure testing |
| 1.P11 | Acceptance checklist |
| 1.P12 | Concept questions |
