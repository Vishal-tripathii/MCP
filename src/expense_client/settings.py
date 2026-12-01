"""Settings for the LLM: where the model runs, which model, and (if needed) the token.

Two places a model can run, chosen with the EXPENSE_LLM_PROVIDER variable:

    local        (default) a model on this computer, run by Hugging Face's free
                 `mlx-lm` library (see local_model.py). No token, no cost,
                 nothing leaves the machine.
    huggingface  a hosted model reached through Hugging Face. Needs the secret
                 HF_TOKEN and credit on the account.

Both speak the same "chat completions" format, so the rest of the client does
not care which one is used. Only this file knows the difference.
"""

import os
from dataclasses import dataclass, field
from urllib.parse import urlparse

from dotenv import load_dotenv

# --- local (mlx-lm) ---------------------------------------------------------
# The local model server (local_model.py) listens on this address on your own
# machine. "/v1" is its OpenAI-compatible API, the same message format hosted
# providers use.
LOCAL_BASE_URL = "http://localhost:8080/v1"
# A small model that supports tool calling and fits in 8 GB of memory: Qwen3
# with 4 billion parameters, compressed ("4bit") to about 2.3 GB for Apple chips.
# The name is its address on huggingface.co, where it is downloaded from once.
LOCAL_DEFAULT_MODEL = "mlx-community/Qwen3-4B-Instruct-2507-4bit"
# Plain http is acceptable only for these: the traffic never leaves the computer.
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}

# --- hosted (Hugging Face) --------------------------------------------------
HUGGINGFACE_DEFAULT_MODEL = "openai/gpt-oss-120b"

PROVIDERS = ("local", "huggingface")


class SettingsError(Exception):
    """A setting is missing or wrong. The message is safe to show the user."""


@dataclass(frozen=True)
class LLMSettings:
    """Everything needed to call the LLM."""

    provider: str
    model: str
    # Address of the API. None means "the Hugging Face default".
    base_url: str | None = None
    # repr=False keeps the token out of print(settings), logs and tracebacks.
    token: str | None = field(default=None, repr=False)


def load_llm_settings() -> LLMSettings:
    """Read the LLM settings from the environment and check them.

    Raises SettingsError with a clear message when something is missing or wrong.
    """

    provider = os.environ.get("EXPENSE_LLM_PROVIDER", "local").strip().lower()
    if provider not in PROVIDERS:
        raise SettingsError(
            f"EXPENSE_LLM_PROVIDER must be one of {', '.join(PROVIDERS)} (got {provider!r})."
        )

    # The model can always be overridden without touching code.
    chosen_model = os.environ.get("EXPENSE_LLM_MODEL", "").strip()

    if provider == "local":
        base_url = os.environ.get("EXPENSE_LLM_BASE_URL", "").strip() or LOCAL_BASE_URL
        _check_local_url(base_url)
        # No token: a local model needs no secret, so the .env file is not even read.
        return LLMSettings(provider, chosen_model or LOCAL_DEFAULT_MODEL, base_url=base_url)

    # provider == "huggingface": the token is required.
    # A real environment variable always wins. Only when HF_TOKEN is not already
    # set do we look for a `.env` file (git-ignored) and read it as variables.
    if "HF_TOKEN" not in os.environ:
        load_dotenv()

    token = os.environ.get("HF_TOKEN", "").strip()
    if not token:
        raise SettingsError(
            "HF_TOKEN is not set. Put a line HF_TOKEN=<your token> in the .env file "
            "in the repo root, or export HF_TOKEN in your shell."
        )
    return LLMSettings(provider, chosen_model or HUGGINGFACE_DEFAULT_MODEL, token=token)


def _check_local_url(base_url: str) -> None:
    """Allow unencrypted http only to this computer; anywhere else must be https.

    Without this check, a typo or a copied setting could send your sentences
    over the network in plain text.
    """
    url = urlparse(base_url)
    if url.scheme == "https" and url.hostname:
        return
    if url.scheme == "http" and url.hostname in LOOPBACK_HOSTS:
        return
    raise SettingsError(
        "EXPENSE_LLM_BASE_URL must be https, or http on localhost (e.g. "
        f"{LOCAL_BASE_URL})."
    )
