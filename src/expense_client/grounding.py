"""Grounding check: did the user really say what the LLM is about to record?

The problem: asked to record "I spent 700 on groceries", the small model does
not always ask how it was paid. Sometimes it fills in CARD by itself. The
server cannot catch that, because CARD is a perfectly valid value.

Telling the model "ask when something is missing" helps, but not reliably:
every rewording of the instructions fixed some sentences and broke others
(PROGRESS.md, Step 2.5). So we stop relying on the model for this and check
in code, where the answer is the same every time:

    Before add_expense runs, the amount and the payment method must be found
    in the user's own words. If one is not there, the expense is not saved and
    the user is asked for it.

"Grounded" means: backed by the source text, not made up. The model is still
free to choose the category and the description; those are judgements. The
amount and the payment method are facts only the user knows.
"""

import re

# The words a user might type for each payment method. Matching whole words
# only, so "card" does not match inside "cardamom".
PAYMENT_WORDS = {
    "UPI": ("upi", "gpay", "google pay", "phonepe", "phone pe", "paytm", "bhim"),
    "CASH": ("cash",),
    "CARD": ("card", "credit", "debit"),
}

# Every payment word, plus the method names themselves, in lower case.
_ALL_PAYMENT_WORDS = {w for words in PAYMENT_WORDS.values() for w in words} | {m.lower() for m in PAYMENT_WORDS}

# How many of the user's latest messages are searched.
MAX_REMEMBERED_MESSAGES = 6

# Numbers in the user's text: 850, 1,200, 99.50
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _contains_word(text: str, word: str) -> bool:
    """True if `word` appears in `text` as a whole word (case-insensitive)."""
    return re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", text.lower()) is not None


def _numbers_in(text: str) -> set[float]:
    """Every number written in the text, as floats ("1,200" -> 1200.0)."""
    numbers = set()
    for match in _NUMBER.findall(text):
        try:
            numbers.add(float(match.replace(",", "")))
        except ValueError:
            pass
    return numbers


class ExpenseGrounding:
    """Remembers what the user said and checks add_expense requests against it."""

    def __init__(self) -> None:
        # What the user has typed since the last expense was saved. Only these
        # messages count: a "by UPI" said about last week's dinner must not
        # excuse a guess for today's groceries.
        self._recent_user_text: list[str] = []
        self._saved_this_turn = False
        # Which detail we last asked the user for: "amount", "payment" or None.
        self._open_question: str | None = None

    def user_said(self, text: str) -> None:
        """Call for every message the user types."""
        self._recent_user_text.append(text)
        # Never look further back than a few messages.
        del self._recent_user_text[:-MAX_REMEMBERED_MESSAGES]

    def tool_ran(self, name: str, is_error: bool) -> None:
        """Call after a tool really ran."""
        if name == "add_expense" and not is_error:
            self._saved_this_turn = True

    def turn_finished(self, question_pending: bool) -> None:
        """Call when the reply to a user message is complete.

        Once an expense is saved and nothing is left to ask, the user's words
        have been used up: forget them, so they can't back a later guess. While
        a question is still open we keep them, because the answer ("cash")
        only makes sense together with the earlier sentence ("700 on groceries").
        """
        if self._saved_this_turn and not question_pending:
            self._recent_user_text.clear()
        self._saved_this_turn = False

    def answers_open_question(self, text: str) -> bool:
        """True if `text` supplies the detail we asked for (a number, or a payment word).

        "cash" answers "How did you pay?". "never mind, show my expenses" does
        not, and must be treated as a new request instead.
        """
        if self._open_question == "amount":
            return bool(_numbers_in(text))
        if self._open_question == "payment":
            return any(_contains_word(text, w) for words in PAYMENT_WORDS.values() for w in words)
        return False

    def check(self, name: str, arguments: dict) -> str | None:
        """Check one tool request. Return None if it may run, else a question for the user.

        May tidy `arguments` in place (e.g. "gpay" -> "UPI"), so that a correct
        answer in the wrong spelling is not rejected by the server.
        """
        self._open_question = None
        if name != "add_expense":
            return None

        said = " ".join(self._recent_user_text)

        # With nothing to describe ("spent 75 gpay"), the model tends to put
        # the payment word in the description ("Gpay"). That is not a
        # description; an empty one is the honest value.
        described = arguments.get("description")
        if isinstance(described, str) and described.strip().lower() in _ALL_PAYMENT_WORDS:
            arguments["description"] = ""
        description = self._description(arguments)

        # --- the amount must be a number the user typed ----------------------
        amount = arguments.get("amount")
        try:
            amount_value = float(amount)
        except (TypeError, ValueError):
            amount_value = None
        typed_numbers = _numbers_in(said)
        if amount_value is None or amount_value not in typed_numbers:
            if len(typed_numbers) == 1:
                # The user typed exactly one number: that is the amount, whatever
                # the model wrote ("Lunch 300" once came back as amount 3).
                arguments["amount"] = amount_value = typed_numbers.pop()
        if amount_value is None or amount_value not in _numbers_in(said):
            self._open_question = "amount"
            return f"How much did you spend{' on ' + description if description else ''}?"

        # --- the payment method must be backed by a word the user typed ------
        method = self._normalise_method(arguments.get("payment_method"))
        if method is not None:
            arguments["payment_method"] = method
        if method is None or not any(_contains_word(said, word) for word in PAYMENT_WORDS[method]):
            # Perhaps the user did name a method and the model picked another.
            mentioned = [
                m for m, words in PAYMENT_WORDS.items() if any(_contains_word(said, w) for w in words)
            ]
            if len(mentioned) == 1:
                # Exactly one method was mentioned: use what the user said.
                arguments["payment_method"] = mentioned[0]
                return None
            self._open_question = "payment"
            return f"How did you pay{' for ' + description if description else ''}: UPI, cash or card?"

        return None

    @staticmethod
    def _normalise_method(value: object) -> str | None:
        """Map what the model wrote ("cash", "GPay", "UPI") to UPI / CASH / CARD."""
        if not isinstance(value, str):
            return None
        cleaned = value.strip().lower()
        for method, words in PAYMENT_WORDS.items():
            if cleaned == method.lower() or cleaned in words:
                return method
        return None

    @staticmethod
    def _description(arguments: dict) -> str:
        """The expense's description in quotes, to make a question specific ('' if none)."""
        description = arguments.get("description")
        if isinstance(description, str) and description.strip():
            return f'"{description.strip()[:60]}"'
        return ""
