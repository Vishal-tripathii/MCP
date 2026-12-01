"""The system message: standing instructions the LLM reads before every conversation.

A conversation sent to an LLM can start with a "system" message. The user never
sees it; it tells the model who it is and what rules to follow.

Ours gives the model two things it needs:

1. Routing rules: which tool fits which kind of request. A large model works
   this out from the tool descriptions alone. Our small local model does not
   always: without these rules it answered "I spent 850 on dinner yesterday"
   by calling get_expenses. The wording below was chosen by testing ten
   sentences against the model (results in PROGRESS.md, Step 2.3).

2. Dates. An LLM has no clock, and a small one makes mistakes when asked to
   calculate "yesterday". So we look the dates up in Python and hand them over
   ready-made, to be copied.

What is deliberately NOT in here: the server's own instructions text (available
over MCP as `client.instructions`). It says the same things in other words, and
in testing the extra text made this small model worse, not better. With a
larger model you would normally pass it along.
"""

import os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

# The same format and default time zone the server uses (they must agree on
# what "today" is). Read from the same environment variable.
DATE_FORMAT = "%d-%m-%Y"
DEFAULT_TIMEZONE = "Asia/Kolkata"


def today_in_user_timezone() -> date:
    """Today's date where the user lives (not UTC, not the computer's zone)."""
    timezone_name = os.environ.get("EXPENSE_TIMEZONE", DEFAULT_TIMEZONE)
    return datetime.now(ZoneInfo(timezone_name)).date()


def build_system_message(today: date | None = None) -> dict:
    """Build the system message for a conversation about expenses.

    `today` can be passed in by tests; normally it is looked up.
    """
    today = today or today_in_user_timezone()

    def label(day: date) -> str:
        return f"{day.strftime(DATE_FORMAT)} ({day.strftime('%A')})"

    # Spell out the days people usually mention, so the model copies a date
    # instead of calculating one.
    recent_days = "\n".join(
        f"- {name}: {label(today - timedelta(days=offset))}"
        for name, offset in (("today", 0), ("yesterday", 1), ("the day before yesterday", 2))
    )

    content = (
        "You are an assistant for a personal expense tracker. "
        "You act by calling the provided tools.\n\n"
        "Which tool to call:\n"
        "- The user says they spent, paid or bought something -> call add_expense right away "
        "with the details. Do NOT call get_expenses first.\n"
        "- The user wants to see, list or total their expenses -> call get_expenses.\n"
        "- The user wants to change, update, delete or remove an expense -> your FIRST step is "
        "always to call get_expenses, to look up the expense and its id yourself. "
        "Never ask the user for an id.\n"
        "- Only ask a question when a required detail is truly missing (for example the amount).\n\n"
        "Dates are written DD-MM-YYYY. Copy from this list, do not calculate:\n"
        f"{recent_days}\n"
        "If the user gives no date, use today.\n"
        "Never invent an expense, an id or a result."
    )
    return {"role": "system", "content": content}
