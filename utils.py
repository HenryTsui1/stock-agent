"""Utility functions for stock analysis agent."""
import re


def call_tool(tool_obj, *args, **kwargs):
    """Call a tool object, including wrapped Agno `@tool` functions.

    Some tool wrappers expose the real callable under attributes like `fn` or
    `entrypoint`. This helper normalizes those shapes so callers can treat tools
    uniformly.
    """
    if callable(tool_obj):
        return tool_obj(*args, **kwargs)
    for attr_name in ("entrypoint", "fn", "func", "__wrapped__"):
        attr = getattr(tool_obj, attr_name, None)
        if callable(attr):
            return attr(*args, **kwargs)
    raise TypeError(f"Tool object {tool_obj!r} is not callable")


def parse_numeric(text: str) -> float | None:
    """Extract the first signed integer/float token from free-form text.

    Returns:
        float | None: Parsed numeric value, or None if no number is found.
    """
    match = re.search(r"([-+]?[0-9]*\.?[0-9]+)", text)
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            return None
    return None
