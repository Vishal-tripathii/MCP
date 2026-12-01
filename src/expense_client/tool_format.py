"""Translate MCP tools into the shape an LLM expects.

MCP and LLM APIs describe a tool with the same three facts (a name, a
description and a JSON Schema for the arguments) but wrap them differently:

    MCP (from tools/list)                 LLM API ("chat completions")
    ---------------------                 ----------------------------
    name                                  {"type": "function",
    description                    ->      "function": {"name": ...,
    input_schema                                        "description": ...,
                                                        "parameters": ...}}

So "giving the LLM our tools" is only a re-wrap. Nothing about the tools is
written by hand here: add a fifth tool to the server and the LLM sees it too.
"""

import copy

from mcp.types import Tool


def mcp_tools_to_llm_tools(tools: list[Tool]) -> list[dict]:
    """Convert the server's tool list into the LLM's `tools` format."""
    return [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": _inline_references(tool.input_schema),
            },
        }
        for tool in tools
    ]


def _inline_references(schema: dict) -> dict:
    """Return a copy of a JSON Schema with its "$ref" shortcuts written out.

    Pydantic avoids repeating itself: the list of categories is stored once
    under "$defs" and the field only says {"$ref": "#/$defs/Category"}. That is
    valid JSON Schema, but a small LLM can miss the link and never see the
    allowed values. Writing the definition directly into the field makes the
    choices impossible to overlook:

        "category": {"$ref": "#/$defs/Category"}
     -> "category": {"enum": ["FOOD", "TRAVEL", ...], "type": "string"}
    """
    schema = copy.deepcopy(schema)  # never modify the object the MCP client gave us
    definitions = schema.pop("$defs", {})

    def resolve(node):
        if isinstance(node, list):
            return [resolve(item) for item in node]
        if not isinstance(node, dict):
            return node

        reference = node.get("$ref", "")
        name = reference.removeprefix("#/$defs/")
        if reference.startswith("#/$defs/") and name in definitions:
            # Start from the definition, then keep the field's own extras
            # (such as its description).
            merged = {**definitions[name], **{k: v for k, v in node.items() if k != "$ref"}}
            merged.pop("title", None)
            return resolve(merged)

        return {key: resolve(value) for key, value in node.items()}

    return resolve(schema)
