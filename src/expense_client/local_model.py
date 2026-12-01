"""Start the local LLM: a small model running on this computer.

Run with: python -m expense_client.local_model      (leave it running; Ctrl+C stops it)

What this does: starts `mlx-lm`'s model server, a free Hugging Face/Apple
library that loads the model into memory and answers "chat completion" requests
on http://localhost:8080. The first start downloads the model (about 2.3 GB)
from huggingface.co; after that it works offline.

Why a separate, long-running program: loading a model takes several seconds and
a few GB of memory. Loading it once and keeping it running means every question
afterwards is answered straight away.

So during Phase 2 there are three programs:

    our client  ──(MCP, stdio)──────────────►  expense MCP server   (the tools)
        │
        └────────(chat completions, HTTP)───►  local model server   (the LLM)

The LLM and the MCP server never talk to each other. Our client sits in the
middle and passes things between them.
"""

import subprocess
import sys
from urllib.parse import urlparse

from expense_client.settings import SettingsError, load_llm_settings


def main() -> int:
    """Start the model server with the model and port from our settings."""
    try:
        settings = load_llm_settings()
    except SettingsError as error:
        print(f"Could not start: {error}", file=sys.stderr)
        return 1

    if settings.provider != "local":
        print("EXPENSE_LLM_PROVIDER is not 'local', so no local model is needed.", file=sys.stderr)
        return 1

    port = urlparse(settings.base_url).port or 8080

    # The command as a list of separate arguments (never one shell string), so
    # no setting value can be misread as an extra command.
    command = [
        sys.executable, "-m", "mlx_lm", "server",
        "--model", settings.model,
        # 127.0.0.1 = reachable from this computer only, not from the network.
        "--host", "127.0.0.1",
        "--port", str(port),
        # By default the server lets any web page open in your browser call it.
        # Restricting the allowed origin closes that door; our client is not a
        # web page, so it is unaffected.
        "--allowed-origins", "http://localhost",
    ]

    print(f"Starting local model {settings.model} on http://127.0.0.1:{port}", file=sys.stderr)
    print("First start downloads the model. Ready when you see 'Starting httpd'. Ctrl+C to stop.", file=sys.stderr)
    try:
        return subprocess.run(command, check=False).returncode
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
