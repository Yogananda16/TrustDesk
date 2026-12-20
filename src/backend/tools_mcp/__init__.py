"""The read-only tools the assistant is allowed to call.

The model never writes SQL. It picks a tool by name and fills in arguments; the
SQL is fixed in `catalog.py` and parameterised. `runner.py` checks the
permission, validates the arguments, runs the query inside the row-level
security transaction, and records the call in the audit log.
"""

from backend.tools_mcp.catalog import TOOLS, Tool, tool_catalog, tools_for
from backend.tools_mcp.errors import (
    BadArguments,
    NoDatabase,
    PermissionDenied,
    ToolError,
    UnknownTool,
)
from backend.tools_mcp.runner import ToolResult, call_tool

__all__ = [
    "TOOLS",
    "BadArguments",
    "NoDatabase",
    "PermissionDenied",
    "Tool",
    "ToolError",
    "ToolResult",
    "UnknownTool",
    "call_tool",
    "tool_catalog",
    "tools_for",
]
