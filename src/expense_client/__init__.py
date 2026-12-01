"""MCP client for the expense tracker server (Phase 2).

A separate package from `expense_tracker` on purpose: client and server are two
programs that only talk through the MCP protocol. This package never imports
`expense_tracker`; everything it knows about the tools, it learns by asking.
"""
