"""Event helpers, timing defaults and JSON-safe serialisation."""

from __future__ import annotations

import math
import uuid
from typing import Any

DEFAULT_TIMING: dict[str, int] = {
    # Real graph runs
    "start": 260,
    "enter": 760,
    "update": 760,
    "tool": 900,
    "tool_end": 540,
    "edge": 410,
    "exit": 120,
    "end": 1700,
    "error": 1400,
    # Auto-explore tours are a touch more deliberate.
    "explore_enter": 980,
    "explore_tool": 760,
    "explore_edge": 410,
    "explore_exit": 90,
    "explore_loop_enter": 850,
    "explore_loop_edge": 380,
    "explore_loop_exit": 80,
    "explore_end": 1950,
    "loop_delay": 2200,
}

ACTIVITY_KINDS = {"think", "tool", "info", "llm", "write", "search", "done", "error", "plan", "review"}


def new_run_id(prefix: str = "run") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def clamp_hold(value: Any, default: int) -> int:
    """Return a finite hold in milliseconds, clamped to a sane range."""
    if value is None or isinstance(value, bool):
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(number):
        return default
    return int(max(0, min(15000, number)))


def sanitize_output(value: Any, *, max_str: int = 1500, max_depth: int = 5, max_items: int = 24, _depth: int = 0) -> Any:
    """Turn graph state into compact, JSON-friendly data for the run:end event."""
    if value is None or isinstance(value, (bool, int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            return str(value)
        return value
    if isinstance(value, str):
        return value if len(value) <= max_str else value[: max_str - 1] + "…"
    if _depth >= max_depth:
        return "…"
    if isinstance(value, dict):
        items = list(value.items())
        out: dict[str, Any] = {}
        for key, item in items[:max_items]:
            out[str(key)] = sanitize_output(item, max_str=max_str, max_depth=max_depth, max_items=max_items, _depth=_depth + 1)
        if len(items) > max_items:
            out["…"] = f"+{len(items) - max_items} more"
        return out
    if isinstance(value, (list, tuple, set)):
        items = list(value)
        out_list = [sanitize_output(item, max_str=max_str, max_depth=max_depth, max_items=max_items, _depth=_depth + 1) for item in items[:max_items]]
        if len(items) > max_items:
            out_list.append(f"… +{len(items) - max_items} more")
        return out_list
    # Pydantic models / dataclasses / LangChain messages.
    for attr in ("model_dump", "dict"):
        fn = getattr(value, attr, None)
        if callable(fn):
            try:
                return sanitize_output(fn(), max_str=max_str, max_depth=max_depth, max_items=max_items, _depth=_depth + 1)
            except Exception:
                pass
    content = getattr(value, "content", None)
    if isinstance(content, (str, list, dict)):
        return sanitize_output(content, max_str=max_str, max_depth=max_depth, max_items=max_items, _depth=_depth + 1)
    try:
        text = str(value)
    except Exception:
        return f"<{type(value).__name__}>"
    return text if len(text) <= max_str else text[: max_str - 1] + "…"
