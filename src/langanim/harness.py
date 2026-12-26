"""LangGraph harness: a callback handler + custom-stream helpers.

Two automatic tracing channels are supported:

1. **LangChain callbacks** — node starts (``on_chain_start`` with
   ``graph:step:*`` tags), tool starts/ends and LLM starts are queued in order.
2. **Custom stream writer** — ``activity(...)`` inside a node sends expressive
   beats (thinking, tool calls, writing…) through ``config.writer``.
"""

from __future__ import annotations

import json
from typing import Any, Callable, Mapping

SENTINEL_NODES = {"__start__", "__end__", "__start", "__end"}
SINK = Callable[[dict[str, Any]], None]


def _node_from_metadata(metadata: Mapping[str, Any] | None) -> str | None:
    if not isinstance(metadata, Mapping):
        return None
    node = metadata.get("langgraph_node")
    if isinstance(node, str) and node and node not in SENTINEL_NODES:
        return node
    return None


def _short(value: Any, limit: int = 160) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value, default=str)
        except Exception:
            text = str(value)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _tool_name(serialized: Any, kwargs: Mapping[str, Any] | None = None) -> str:
    if isinstance(serialized, Mapping):
        name = serialized.get("name")
        if isinstance(name, str) and name:
            return name
        ident = serialized.get("id")
        if isinstance(ident, (list, tuple)) and ident:
            return str(ident[-1])
    if isinstance(serialized, str) and serialized:
        return serialized
    if kwargs:
        for key in ("name", "tool_name"):
            if isinstance(kwargs.get(key), str) and kwargs[key]:
                return str(kwargs[key])
    return "tool"


def _model_name(serialized: Any, kwargs: Mapping[str, Any] | None = None) -> str:
    if isinstance(serialized, Mapping):
        for key in ("name", "model_name"):
            value = serialized.get(key)
            if isinstance(value, str) and value:
                return value
        ident = serialized.get("id")
        if isinstance(ident, (list, tuple)) and ident:
            return str(ident[-1])
    if kwargs:
        for key in ("name", "model_name"):
            value = kwargs.get(key)
            if isinstance(value, str) and value:
                return value
    return "model"


def create_harness_callback(sink: SINK) -> Any:
    """Build a LangChain callback handler that buffers harness beats into ``sink``."""
    try:
        from langchain_core.callbacks import BaseCallbackHandler  # type: ignore
    except Exception:  # pragma: no cover - langchain_core is optional at import time
        BaseCallbackHandler = object  # type: ignore

    class HarnessCallback(BaseCallbackHandler):  # type: ignore[misc, valid-type]
        """Passive tracer. It never blocks, retries or alters graph execution."""

        def __init__(self) -> None:
            try:
                super().__init__()
            except Exception:
                pass

        # --- graph nodes -------------------------------------------------
        def on_chain_start(
            self,
            serialized: Any,
            inputs: Any,
            *,
            run_id: Any = None,
            parent_run_id: Any = None,
            tags: list[str] | None = None,
            metadata: Mapping[str, Any] | None = None,
            **kwargs: Any,
        ) -> Any:
            node = _node_from_metadata(metadata)
            if not node:
                return None
            tags = list(tags or [])
            # Conditional-path functions show up as nested chains (seq:step:*);
            # they are part of a node we are already visiting.
            if any(tag.startswith("seq:") for tag in tags):
                return None
            if any(tag.startswith("graph:step:") for tag in tags) or not tags:
                sink({"kind": "node_start", "node": node})
            return None

        # --- tools ---------------------------------------------------------
        def on_tool_start(
            self,
            serialized: Any,
            input_str: str,
            *,
            run_id: Any = None,
            parent_run_id: Any = None,
            tags: list[str] | None = None,
            metadata: Mapping[str, Any] | None = None,
            inputs: Mapping[str, Any] | None = None,
            **kwargs: Any,
        ) -> Any:
            sink(
                {
                    "kind": "tool_start",
                    "node": _node_from_metadata(metadata),
                    "name": _tool_name(serialized, kwargs),
                    "input": _short(input_str if input_str is not None else inputs),
                }
            )
            return None

        def on_tool_end(self, output: Any, **kwargs: Any) -> Any:
            sink(
                {
                    "kind": "tool_end",
                    "node": _node_from_metadata(kwargs.get("metadata")),
                    "name": _tool_name(kwargs.get("serialized"), kwargs),
                    "output": _short(output),
                }
            )
            return None

        def on_tool_error(self, error: BaseException, **kwargs: Any) -> Any:
            sink(
                {
                    "kind": "tool_end",
                    "node": _node_from_metadata(kwargs.get("metadata")),
                    "name": _tool_name(kwargs.get("serialized"), kwargs),
                    "error": _short(error),
                }
            )
            return None

        # --- models ---------------------------------------------------------
        def on_chat_model_start(
            self,
            serialized: Any,
            messages: Any,
            *,
            run_id: Any = None,
            parent_run_id: Any = None,
            tags: list[str] | None = None,
            metadata: Mapping[str, Any] | None = None,
            **kwargs: Any,
        ) -> Any:
            node = _node_from_metadata(metadata)
            if node:
                sink({"kind": "llm_start", "node": node, "name": _model_name(serialized, kwargs)})
            return None

        def on_llm_start(
            self,
            serialized: Any,
            prompts: Any,
            *,
            run_id: Any = None,
            parent_run_id: Any = None,
            tags: list[str] | None = None,
            metadata: Mapping[str, Any] | None = None,
            **kwargs: Any,
        ) -> Any:
            node = _node_from_metadata(metadata)
            if node:
                sink({"kind": "llm_start", "node": node, "name": _model_name(serialized, kwargs)})
            return None

    return HarnessCallback()


def activity(
    *,
    kind: str = "think",
    text: str | None = None,
    tool: str | None = None,
    narration: str | None = None,
    hold: int | None = None,
    end: bool = False,
    **extra: Any,
) -> bool:
    """Describe what an agent is doing from inside a LangGraph node.

    Uses LangGraph's stream writer under the hood, so it needs no ``config``
    argument. Outside of a streaming run it is a safe no-op.

    Examples
    --------
    >>> activity(kind="tool", tool="web.search", text="Searching the web")
    >>> activity(kind="info", text="Read 12 sources", narration="Scout found 12 sources.")
    """
    try:
        from langgraph.config import get_stream_writer  # type: ignore

        writer = get_stream_writer()
    except Exception:
        return False
    payload: dict[str, Any] = {"type": "langanim:activity", "kind": str(kind)}
    # Attribute the beat to the node that emitted it. This matters when a graph
    # fans out in parallel and several nodes are running at the same time.
    try:
        from langgraph.config import get_config  # type: ignore

        cfg = get_config() or {}
        meta = cfg.get("metadata") if isinstance(cfg, Mapping) else None
        node_name = meta.get("langgraph_node") if isinstance(meta, Mapping) else None
        if isinstance(node_name, str) and node_name and node_name not in SENTINEL_NODES:
            payload["node"] = node_name
    except Exception:
        pass
    if tool:
        payload["tool"] = str(tool)
    if text is not None:
        payload["text"] = str(text)
    if narration:
        payload["narration"] = str(narration)
    if hold is not None:
        payload["hold"] = hold
    if end:
        payload["end"] = True
    for key, value in extra.items():
        if value is not None:
            payload[key] = value
    try:
        writer(payload)
        return True
    except Exception:
        return False


def _clean_kind(value: Any) -> str:
    raw = str(value or "").strip().lower().replace(":", "_").replace("-", "_")
    aliases = {
        "thought": "think",
        "thinking": "think",
        "planning": "plan",
        "tool_call": "tool",
        "tool_start": "tool",
        "searching": "search",
        "writing": "write",
        "reviewing": "review",
        "message": "info",
        "update": "info",
        "done": "done",
    }
    return aliases.get(raw, raw or "think")


def parse_activity_payload(payload: Any, default_node: str | None = None) -> dict[str, Any] | None:
    """Normalise a custom writer payload into an action dict.

    Accepted shapes::

        {"type": "langanim:activity", "kind": "tool", "tool": "web.search", "text": "..."}
        {"type": "tool:start", "name": "web.search", "narration": "..."}
        {"type": "tool:end", "name": "web.search", "text": "12 results"}
        {"type": "node:update", "text": "Reading sources", "kind": "info"}
        {"type": "caption", "text": "..."}
        {"type": "activity", "text": "Thinking...", "kind": "think"}

    Any plain mapping containing ``text`` / ``kind`` / ``tool`` is treated as an
    activity too, which keeps custom writers friendly.
    """
    if not isinstance(payload, Mapping):
        return None
    data = dict(payload)
    raw_type = str(data.get("type") or data.get("event") or "").strip().lower()
    if raw_type.startswith("langanim:"):
        raw_type = raw_type.split(":", 1)[1]
    # Accept both ``tool:start`` / ``tool-start`` / ``tool_start`` spellings.
    raw_type = raw_type.replace("-", "_").replace(":", "_")

    node = data.get("node") or data.get("agent") or default_node
    node = str(node) if node else None
    kind = _clean_kind(data.get("kind") or raw_type or ("tool" if data.get("tool") else "think"))
    text = data.get("text")
    if text is None:
        text = data.get("label")
    if text is None:
        text = data.get("activity")
    if text is None:
        text = data.get("message")
    text = str(text) if text is not None else None
    narration = data.get("narration") or data.get("caption")
    narration = str(narration) if narration else None
    hold = data.get("hold")
    tool = data.get("tool") or data.get("name") or data.get("tool_name")
    tool = str(tool) if tool else None

    if raw_type == "caption" and text:
        return {"action": "caption", "node": node, "text": text, "hold": hold}

    is_explicit = raw_type in {
        "activity",
        "tool",
        "tool_start",
        "tool_end",
        "update",
        "node_update",
        "caption",
        "info",
        "think",
        "thinking",
        "llm",
        "write",
        "search",
        "done",
        "plan",
        "review",
    }
    if not is_explicit and not any(k in data for k in ("text", "kind", "tool", "narration", "activity")):
        return None

    wants_end = bool(data.get("end") or data.get("done"))
    if raw_type == "tool_end" or (wants_end and (tool or raw_type in ("tool", "tool_start", "activity"))):
        return {
            "action": "tool_end",
            "node": node,
            "name": tool or "tool",
            "text": text,
            "narration": narration,
            "hold": hold,
        }
    if raw_type in ("tool_start", "tool") or (tool and not wants_end):
        if not tool:
            return {"action": "update", "node": node, "kind": "info", "text": text or narration, "narration": narration, "hold": hold}
        return {
            "action": "tool_start",
            "node": node,
            "name": tool,
            "text": text or tool,
            "narration": narration,
            "hold": hold,
        }
    if raw_type in ("update", "node_update", "activity", "caption"):
        if raw_type == "caption":
            return {"action": "caption", "node": node, "text": text or narration, "hold": hold}
    if text or narration:
        return {
            "action": "update",
            "node": node,
            "kind": kind if kind not in ("activity", "node_update") else "info",
            "text": text or narration,
            "narration": narration,
            "hold": hold,
        }
    return None
