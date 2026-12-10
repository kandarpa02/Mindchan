"""Deterministic history compaction for long agent sessions.

Long sessions are limited by the context window, not by the number of model
turns. This module shrinks old tool outputs and old message text before each
model call while leaving recent turns, tool-call arguments, and the stored
session untouched.

It is intentionally deterministic: no extra model call and no summarisation.
That makes it cheap enough to run on every turn. A future layer can replace the
old prefix with a persisted summary when the remaining window is still tight.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

from .resilience import sanitize_model_input

DEFAULT_KEEP_RECENT_ITEMS = 16
DEFAULT_MAX_TOOL_OUTPUT_CHARS = 2000
DEFAULT_MAX_TEXT_CHARS = 12000
_COMPACTED_TYPES = {"function_call_output", "message"}
_TEXT_PART_KEYS = {
    "input_text",
    "output_text",
    "text",
    "summary_text",
    "reasoning_text",
}


def _int_env(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if not raw:
        return default
    try:
        return max(1, int(raw))
    except ValueError:
        return default


def _value(item: Any, key: str, default: Any = None) -> Any:
    if isinstance(item, Mapping):
        return item.get(key, default)
    return getattr(item, key, default)


def _replace(item: Any, **updates: Any) -> Any:
    if isinstance(item, Mapping):
        return {**item, **updates}
    model_copy = getattr(item, "model_copy", None)
    if callable(model_copy):
        return model_copy(update=updates)
    return item


def _truncate(text: str, limit: int) -> str:
    if limit < 64 or len(text) <= limit:
        return text
    omitted = len(text) - limit
    head = limit * 3 // 4
    tail = limit - head
    return (
        f"{text[:head]}\n"
        f"… [compacted {omitted:,} characters] …\n"
        f"{text[-tail:]}"
    )


def _compact_content(content: Any, limit: int) -> Any:
    if isinstance(content, str):
        return _truncate(content, limit)
    if not isinstance(content, list):
        return content
    parts: list[Any] = []
    changed = False
    for part in content:
        if (
            isinstance(part, Mapping)
            and part.get("type") in _TEXT_PART_KEYS
            and isinstance(part.get("text"), str)
        ):
            new_text = _truncate(part["text"], limit)
            changed = changed or new_text is not part["text"]
            parts.append({**part, "text": new_text})
        else:
            parts.append(part)
    return parts if changed else content


def compact_items(
    items: Any,
    *,
    keep_recent: int = DEFAULT_KEEP_RECENT_ITEMS,
    max_tool_output_chars: int = DEFAULT_MAX_TOOL_OUTPUT_CHARS,
    max_text_chars: int = DEFAULT_MAX_TEXT_CHARS,
) -> Any:
    """Trim old item payloads without dropping items or mutating the input."""

    if not isinstance(items, list) or not items:
        return items
    boundary = max(0, len(items) - max(1, keep_recent))
    if boundary == 0:
        return items

    compacted: list[Any] = []
    for index, item in enumerate(items):
        if index >= boundary or _value(item, "type") not in _COMPACTED_TYPES:
            compacted.append(item)
            continue

        if _value(item, "type") == "function_call_output":
            output = _value(item, "output")
            if isinstance(output, str) and len(output) > max_tool_output_chars:
                compacted.append(
                    _replace(
                        item,
                        output=_truncate(output, max_tool_output_chars),
                    )
                )
            else:
                compacted.append(item)
            continue

        content = _value(item, "content")
        new_content = _compact_content(content, max_text_chars)
        if new_content is content:
            compacted.append(item)
        else:
            compacted.append(_replace(item, content=new_content))
    return compacted


def compact_model_input(data: Any) -> Any:
    """``RunConfig.call_model_input_filter`` for sanitizing and compaction.

    Sanitisation runs first so malformed historical tool calls are repaired
    before the provider validates them. Compaction then trims only old
    payloads, leaving tool-call arguments and recent turns exactly as-is.
    """

    tools = getattr(getattr(data, "agent", None), "tools", ()) or ()
    items = sanitize_model_input(data.model_data.input, tools)
    data.model_data.input = compact_items(
        items,
        keep_recent=_int_env(
            "MINDCHAN_COMPACT_KEEP_RECENT", DEFAULT_KEEP_RECENT_ITEMS
        ),
        max_tool_output_chars=_int_env(
            "MINDCHAN_MAX_TOOL_OUTPUT_CHARS", DEFAULT_MAX_TOOL_OUTPUT_CHARS
        ),
        max_text_chars=_int_env(
            "MINDCHAN_MAX_TEXT_CHARS", DEFAULT_MAX_TEXT_CHARS
        ),
    )
    return data.model_data


__all__ = [
    "DEFAULT_KEEP_RECENT_ITEMS",
    "DEFAULT_MAX_TEXT_CHARS",
    "DEFAULT_MAX_TOOL_OUTPUT_CHARS",
    "compact_items",
    "compact_model_input",
]
