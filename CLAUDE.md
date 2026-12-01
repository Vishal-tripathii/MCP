# CLAUDE.md

This repo is a step-by-step MCP learning project (Python expense tracker MCP server).

**Before doing anything, read [HANDOFF.md](HANDOFF.md)**: the full plan, decisions, the user's
working preferences, current checkpoint and detailed next steps. [PROGRESS.md](PROGRESS.md) is the
per-step build log.

Short version of the rules:
- One step at a time; test it; update PROGRESS.md; stop and wait for "go".
- Python only, no TypeScript comparisons. Learning-oriented comments in code.
- Commit/push only when asked. Never add Claude as co-author.
- Run Python via `.venv/bin/python` on macOS, `.venv\Scripts\python` on Windows (MCP SDK v2: `from mcp.server.mcpserver import MCPServer`).
- When a step finishes, also update the checkpoint line and next steps in HANDOFF.md.
