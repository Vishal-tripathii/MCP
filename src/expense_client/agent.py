"""The loop that joins the LLM and the MCP server. This is what makes an "agent".

Neither side can do the job alone:
- the LLM understands the sentence but cannot touch any data;
- the MCP server can change data but understands only exact tool calls.

Our program stands between them and passes messages back and forth:

    you:  "I spent 850 on dinner yesterday by UPI"
      1. we -> LLM:     the conversation + the list of tools
      2. LLM -> we:     "call add_expense with {...}"            (a request)
      3. we -> server:  tools/call add_expense {...}             (we run it)
      4. server -> we:  the created expense                      (the result)
      5. we -> LLM:     the conversation + that result
      6. LLM -> we:     "Recorded ₹850 for dinner on 30-11-2026" (plain text)

Steps 2-5 repeat for as long as the LLM keeps asking for tools ("delete my
dinner expense" needs two rounds: get_expenses to find the id, then
delete_expense). The loop ends when the LLM answers in plain text.

Safety: everything the LLM writes is treated as untrusted input, like text
typed by a stranger. Between step 2 and step 3 every request is checked:

    a. is it a tool the server offered, with well-formed arguments?
    b. do the facts in it come from the user, or did the model make them up?
       (grounding.py; if something is missing we ask the user instead)
    c. is it risky? then the human must say yes
    d. finally the server validates it again
"""

import json
from collections.abc import Awaitable, Callable

import anyio
import mcp
from huggingface_hub import InferenceClient
from mcp.types import Tool

from expense_client.grounding import ExpenseGrounding
from expense_client.llm import chat
from expense_client.settings import LLMSettings
from expense_client.tool_format import mcp_tools_to_llm_tools

# Most requests need 1 or 2 tool rounds. The cap stops a confused model from
# calling tools forever.
MAX_TOOL_ROUNDS = 5

# Limits on text we pass between the two sides, so one huge value can't flood
# the conversation.
MAX_ARGUMENTS_CHARS = 4_000
MAX_TOOL_RESULT_CHARS = 8_000

# The conversation is re-sent to the model on every call and only ever grows.
# Beyond this many messages we drop the oldest turns, so a long chat cannot
# outgrow what the model is able to read.
MAX_HISTORY_MESSAGES = 40

# A reply this short, right after the model asked a question, is taken as the answer.
MAX_SHORT_ANSWER_WORDS = 6

# Asked before a risky tool runs: receives the tool name and arguments, returns
# True to allow it. Supplied by whoever talks to the human (see __main__.py).
Approver = Callable[[str, dict], Awaitable[bool]]
# Receives progress lines ("LLM asks: add_expense ..."), so the caller can show them.
Tracer = Callable[[str], None]


class ExpenseAgent:
    """One LLM + one connected MCP server + the conversation between them."""

    def __init__(
        self,
        llm: InferenceClient,
        settings: LLMSettings,
        server: mcp.Client,
        mcp_tools: list[Tool],
        system_message: dict,
        approve: Approver,
        trace: Tracer = lambda line: None,
        grounding: ExpenseGrounding | None = None,
    ) -> None:
        self._llm = llm
        self._settings = settings
        self._server = server
        self._approve = approve
        self._trace = trace
        # Checks that facts in a request come from the user (see grounding.py).
        self._grounding = grounding

        # The tools, by name, exactly as the server listed them. This is the
        # allow-list: a tool the server never offered cannot be called.
        self._tools = {tool.name: tool for tool in mcp_tools}
        # The same tools re-wrapped for the LLM (Step 2.3).
        self._llm_tools = mcp_tools_to_llm_tools(mcp_tools)

        # The whole conversation so far. The LLM has no memory, so this list is
        # sent again on every call; it is the model's only view of the past.
        self.messages: list[dict] = [system_message]

        # When we had to ask the user for a missing detail, we remember the
        # sentence that was incomplete and where it sits in `messages`.
        self._incomplete_sentence: str | None = None
        self._incomplete_index = 0
        # True when the question came from the model's own words, not from our check.
        self._model_asked = False

    async def ask(self, sentence: str) -> str:
        """Handle one message from the user and return the reply."""

        # Is this the answer to a question we asked ("How did you pay?" -> "cash")?
        # A bare "cash" means little to a small model. So we rewind the
        # conversation to before the incomplete sentence and send both parts as
        # one complete message, which is the case the model handles well.
        if self._incomplete_sentence is not None:
            is_answer = (
                self._grounding is not None and self._grounding.answers_open_question(sentence)
            ) or (self._model_asked and len(sentence.split()) <= MAX_SHORT_ANSWER_WORDS)
            if is_answer:
                del self.messages[self._incomplete_index :]
                sentence = f"{self._incomplete_sentence}\nAdditional detail from me: {sentence}"
            self._incomplete_sentence = None
        self._model_asked = False
        tools_ran = False

        turn_start = len(self.messages)
        self.messages.append({"role": "user", "content": sentence})
        self._trim_history()
        turn_start = min(turn_start, len(self.messages) - 1)
        if self._grounding:
            self._grounding.user_said(sentence)

        for _ in range(MAX_TOOL_ROUNDS):
            # chat() blocks while the model thinks. Running it in a worker
            # thread keeps the connection to the MCP server alive meanwhile.
            response = await anyio.to_thread.run_sync(
                lambda: chat(self._llm, self._settings, self.messages, self._llm_tools)
            )
            reply = response.choices[0].message

            # Plain text = the final answer.
            if not reply.tool_calls:
                answer = reply.content or ""
                # The model did nothing and asked something back ("How much did
                # you spend?"). Remember the sentence: a short reply next is
                # probably the answer, and gets joined to it the same way.
                if not tools_ran and "?" in answer:
                    self._incomplete_sentence = sentence
                    self._incomplete_index = turn_start
                    self._model_asked = True
                return self._finish(answer)

            # The LLM asked for one or more tools. Read each request's arguments
            # once (text written by the model -> a checked dict, or an error).
            requests = [
                (call.id, call.function.name, self._parse_arguments(call.function.arguments))
                for call in reply.tool_calls
            ]

            # Check the facts BEFORE running anything. If any request contains
            # a detail the user never gave, none of them runs: we ask the user
            # and wait. (Running half of them would save some expenses twice
            # once the user answers and the sentence is processed again.)
            question = self._missing_detail(requests)
            if question:
                self._trace(f"  not run:   a detail is missing, asking the user: {question}")
                self._incomplete_sentence = sentence
                self._incomplete_index = turn_start
                return self._finish(question, question_pending=True)

            # Record the LLM's request in the conversation, in the format the
            # LLM API expects...
            self.messages.append(
                {
                    "role": "assistant",
                    "content": reply.content or "",
                    "tool_calls": [
                        {
                            "id": call_id,
                            "type": "function",
                            "function": {
                                "name": name,
                                "arguments": json.dumps(arguments)
                                if isinstance(arguments, dict)
                                else "{}",
                            },
                        }
                        for call_id, name, arguments in requests
                    ],
                }
            )
            # ...then run each one and add its result as a "tool" message. The
            # id links a result to the request it answers.
            tools_ran = True
            for call_id, name, arguments in requests:
                result_text = await self._run_tool_call(name, arguments)
                self.messages.append({"role": "tool", "tool_call_id": call_id, "content": result_text})
            # Loop again: the LLM now sees the results and decides what is next.

        # The model kept asking for tools. Stop and say so, instead of looping on.
        return self._finish(
            f"Stopped: the assistant used {MAX_TOOL_ROUNDS} rounds of tools without finishing."
        )

    # ------------------------------------------------------------------ helpers

    def _finish(self, answer: str, question_pending: bool = False) -> str:
        """Record the reply of this turn in the conversation and return it."""
        self.messages.append({"role": "assistant", "content": answer})
        if self._grounding:
            self._grounding.turn_finished(question_pending)
        return answer

    def _trim_history(self) -> None:
        """Drop the oldest turns once the conversation gets long.

        The system message (index 0) always stays. We cut only at the start of
        a user message, so a tool request is never separated from its result:
        the model would be confused by half a tool exchange.
        """
        while len(self.messages) > MAX_HISTORY_MESSAGES:
            user_positions = [i for i, m in enumerate(self.messages) if m["role"] == "user"]
            if len(user_positions) < 2:
                return
            # Everything before the second user message is the oldest turn.
            del self.messages[1 : user_positions[1]]

    @staticmethod
    def _parse_arguments(raw_arguments: object) -> dict | str:
        """Turn the model's arguments into a dict, or return an error message.

        The arguments are text written by the model. They must be a JSON object
        of sensible size; we parse them as data and never execute them.
        """
        if isinstance(raw_arguments, str):
            if len(raw_arguments) > MAX_ARGUMENTS_CHARS:
                return "Error: the arguments are too long."
            try:
                raw_arguments = json.loads(raw_arguments or "{}")
            except json.JSONDecodeError:
                return "Error: the arguments were not valid JSON. Send a JSON object."
        if not isinstance(raw_arguments, dict):
            return "Error: the arguments must be a JSON object."
        return raw_arguments

    def _missing_detail(self, requests: list[tuple[str, str, dict | str]]) -> str | None:
        """Return a question for the user if a request contains a made-up fact."""
        if not self._grounding:
            return None
        for _, name, arguments in requests:
            if isinstance(arguments, dict) and name in self._tools:
                question = self._grounding.check(name, arguments)
                if question:
                    self._trace(f"  LLM asks:  {name}({json.dumps(arguments, ensure_ascii=False)})")
                    return question
        return None

    async def _run_tool_call(self, name: str, arguments: dict | str) -> str:
        """Check one tool request from the LLM, run it on the server, return the result text.

        Never raises for a bad request. Problems are returned as text, because
        that text goes back to the LLM, which can then correct itself (the same
        idea as the server's tool errors in Phase 1).
        """

        # 1. Only tools the server actually offered.
        tool = self._tools.get(name)
        if tool is None:
            self._trace(f"  refused:   unknown tool {name!r}")
            return f"Error: there is no tool named {name!r}. Available: {', '.join(self._tools)}."

        # 2. Arguments that could not be read (see _parse_arguments).
        if isinstance(arguments, str):
            self._trace(f"  refused:   {name}: {arguments}")
            return arguments

        self._trace(f"  LLM asks:  {name}({json.dumps(arguments, ensure_ascii=False)})")

        # 3. Risky tools need a yes from the human. The server marks them with
        #    destructive_hint (Phase 1, annotations); here that hint finally
        #    gets used. The LLM cannot grant this permission to itself.
        annotations = tool.annotations
        if annotations is not None and annotations.destructive_hint:
            if not await self._approve(name, arguments):
                self._trace("  not run:   the user said no")
                return (
                    "Not done: the user did not approve this action. "
                    "Do not try it again; tell the user it was cancelled."
                )

        # 4. Run it. The server validates the arguments again (types, ranges,
        #    business rules); a failure comes back as is_error, not an exception.
        result = await self._server.call_tool(name, arguments)
        if self._grounding:
            self._grounding.tool_ran(name, bool(result.is_error))

        text = "\n".join(block.text for block in result.content if getattr(block, "text", None))
        text = text[:MAX_TOOL_RESULT_CHARS] or "(no content)"

        self._trace(f"  server:    {'ERROR ' if result.is_error else ''}{' '.join(text.split())[:200]}")
        return text
