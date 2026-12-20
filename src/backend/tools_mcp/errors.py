"""What can go wrong when a tool is called."""

from __future__ import annotations


class ToolError(Exception):
    """Base class, so a caller can catch every tool problem at once."""


class UnknownTool(ToolError):
    """No tool by that name. Guessing a name must never reach the database."""


class PermissionDenied(ToolError):
    """The caller's role does not have the permission this tool needs."""


class BadArguments(ToolError):
    """The arguments are missing, the wrong type, or out of range."""


class NoDatabase(ToolError):
    """The server has no database configured. Checked last, after every rule
    that needs no database at all (unknown tool, permission, arguments), so
    those still answer correctly on a server that only has /health running."""
