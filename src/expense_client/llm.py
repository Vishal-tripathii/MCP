"""Talking to the LLM (a local model via mlx-lm, or a hosted one via Hugging Face).

An LLM API is simple at its core: we send a list of messages (the conversation
so far) and get back one new message from the model. That is called a
"chat completion".

    messages = [{"role": "user", "content": "Hello"}]      -> we send
    reply    = {"role": "assistant", "content": "Hi!"}     <- we get back

The model remembers nothing between calls. If we want it to know what was said
earlier, we must send the earlier messages again. Later steps rely on this.

This file knows nothing about MCP. It only knows how to ask the model.
"""

import httpx2  # the HTTP library huggingface_hub uses; needed for its network errors
from huggingface_hub import ChatCompletionOutput, InferenceClient
from huggingface_hub.errors import HfHubHTTPError, InferenceTimeoutError

from expense_client.settings import LLMSettings

# Give up if the model has not answered within this many seconds. Generous,
# because a local model must first be loaded into memory (slow the first time).
REQUEST_TIMEOUT_SECONDS = 180

# Upper limit on the length of one reply, so a runaway answer can't go on forever.
MAX_REPLY_TOKENS = 800


class LLMError(Exception):
    """The LLM call failed. The message is safe to show the user."""


def create_llm_client(settings: LLMSettings) -> InferenceClient:
    """Create the object that sends requests to the model's API.

    Nothing is sent yet. InferenceClient speaks the common "chat completions"
    format, so the same class works for Hugging Face and for our local model server.
    """
    if settings.provider == "local":
        return InferenceClient(
            base_url=settings.base_url,
            # The local server ignores the key, but we must pass *something*: otherwise the
            # library would look for a saved Hugging Face login and send that
            # real token to this address. A dummy value prevents the leak.
            api_key="local",
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    # Hosted: the token travels in the Authorization header of each HTTPS request.
    return InferenceClient(token=settings.token, timeout=REQUEST_TIMEOUT_SECONDS)


def chat(
    client: InferenceClient,
    settings: LLMSettings,
    messages: list[dict],
    tools: list[dict] | None = None,
) -> ChatCompletionOutput:
    """Send the conversation to the model and return its response.

    `messages` is the whole conversation so far, oldest first. Each message is
    a dict with a "role" ("system", "user" or "assistant") and "content".

    `tools` is an optional list of tool descriptions (see tool_format.py). When
    given, the model may answer with a *request to call a tool* instead of
    text. The model never runs anything itself: it only says which tool and
    which arguments. Running it is our job.

    Raises LLMError with a plain explanation when the call fails.
    """
    try:
        return client.chat_completion(
            messages=messages,
            model=settings.model,
            max_tokens=MAX_REPLY_TOKENS,
            tools=tools,
            # 0 = always pick the most likely answer. For choosing tools and
            # filling in arguments we want consistency, not creativity.
            temperature=0,
        )
    except InferenceTimeoutError as error:
        raise LLMError(
            f"The model did not answer within {REQUEST_TIMEOUT_SECONDS} seconds. Try again."
        ) from error
    except HfHubHTTPError as error:
        # The API answered, but with an error status (401, 404, ...).
        raise LLMError(_explain_http_error(error, settings)) from error
    except httpx2.TransportError as error:
        # No answer at all: nothing is listening at the address, or no network.
        raise LLMError(_explain_unreachable(settings)) from error


def _explain_unreachable(settings: LLMSettings) -> str:
    """One sentence for "could not connect at all"."""
    if settings.provider == "local":
        return (
            f"Could not reach the local model server at {settings.base_url}. "
            "Start it in another terminal with: .venv/bin/python -m expense_client.local_model"
        )
    return "Could not reach Hugging Face. Check your internet connection."


def _explain_http_error(error: HfHubHTTPError, settings: LLMSettings) -> str:
    """Turn an HTTP failure into one helpful sentence.

    We choose the wording ourselves from the status code instead of echoing the
    raw server response, so nothing unexpected (or secret) ends up on screen.
    """
    status = error.response.status_code if error.response is not None else None

    if settings.provider == "local":
        if status == 404:
            return (
                f"The local model server does not have {settings.model!r}. Restart it with: "
                ".venv/bin/python -m expense_client.local_model"
            )
        return f"The local model server returned an error (HTTP {status}). Try again."

    explanations = {
        401: "Hugging Face rejected the token (401). Check that HF_TOKEN is correct and not revoked.",
        402: (
            "No credit left on the Hugging Face account (402). Free accounts get no monthly "
            "credits: add credit at https://huggingface.co/settings/billing or use the local provider."
        ),
        403: (
            "The token is not allowed to call models (403). It needs the fine-grained "
            "permission 'Make calls to Inference Providers'."
        ),
        404: f"Model {settings.model!r} was not found or no provider serves it (404). Check EXPENSE_LLM_MODEL.",
        429: "Too many requests (429). Wait a little and try again.",
    }
    if status in explanations:
        return explanations[status]
    return f"The LLM request failed (HTTP {status}). Try again later."
