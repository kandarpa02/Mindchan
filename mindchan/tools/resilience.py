"""Conservative recovery for malformed model-generated tool arguments."""

from __future__ import annotations

import dataclasses
import json
import logging
import re
from collections.abc import Mapping, Sequence
from typing import Any

from agents import FunctionTool

logger = logging.getLogger(__name__)

JSON_REPAIRED_MARKER = "_mindchan_json_repairing_invoker"
_UNREPAIRABLE_ARGUMENTS_MESSAGE = (
    "The tool call was not executed because its arguments were not a valid JSON "
    "object. Inspect the tool schema and issue a new call with complete, valid "
    "JSON. Do not repeat the malformed call."
)


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"Non-standard JSON constant: {value}")


def _json_object(raw: str) -> dict[str, Any] | None:
    parsed = json.loads(raw, parse_constant=_reject_json_constant)
    return parsed if isinstance(parsed, dict) else None


def _matches_json_type(value: Any, expected: str) -> bool:
    return {
        "string": lambda: isinstance(value, str),
        "integer": lambda: isinstance(value, int) and not isinstance(value, bool),
        "number": lambda: isinstance(value, (int, float)) and not isinstance(value, bool),
        "boolean": lambda: isinstance(value, bool),
        "object": lambda: isinstance(value, dict),
        "array": lambda: isinstance(value, list),
        "null": lambda: value is None,
    }.get(expected, lambda: True)()


def _schema_accepts_arguments(arguments: dict[str, Any], schema: Mapping[str, Any]) -> bool:
    """Check basic object constraints without replacing the tool's own validation."""
    if schema.get("type") != "object":
        return False
    required = schema.get("required", [])
    if not isinstance(required, list) or not all(
        isinstance(name, str) and name in arguments for name in required
    ):
        return False
    properties = schema.get("properties", {})
    if not isinstance(properties, Mapping):
        return False
    if schema.get("additionalProperties") is False and any(
        name not in properties for name in arguments
    ):
        return False
    for name, value in arguments.items():
        field_schema = properties.get(name)
        if isinstance(field_schema, Mapping) and isinstance(field_schema.get("type"), str):
            if not _matches_json_type(value, field_schema["type"]):
                return False
    return True


def _repair_json_syntax(raw: str) -> str:
    """Repair local syntax errors; never invent fields or finish truncated input."""
    repaired: list[str] = []
    in_string = False
    index = 0
    while index < len(raw):
        char = raw[index]
        if in_string:
            if char == "\\":
                # Preserve escapes verbatim. Even a valid escape can be intentional
                # Windows-path text, so changing it would be a guess.
                repaired.append(char)
                if index + 1 < len(raw):
                    repaired.append(raw[index + 1])
                    index += 2
                    continue
            elif char == '"':
                following = index + 1
                while following < len(raw) and raw[following].isspace():
                    following += 1
                if following < len(raw) and raw[following] in ",}]:":
                    in_string = False
                    repaired.append(char)
                elif following == len(raw):
                    repaired.append(char)
                else:
                    # This unescaped quote is a common source of
                    # "Expecting value: line 1 column ..." failures.
                    repaired.append('\\"')
            elif ord(char) < 0x20:
                escapes = {"\b": "\\b", "\f": "\\f", "\n": "\\n", "\r": "\\r", "\t": "\\t"}
                repaired.append(escapes.get(char, f"\\u{ord(char):04x}"))
            else:
                repaired.append(char)
        else:
            if char == '"':
                in_string = True
                repaired.append(char)
            elif char == ",":
                following = index + 1
                while following < len(raw) and raw[following].isspace():
                    following += 1
                if following >= len(raw) or raw[following] not in "}]":
                    repaired.append(char)
                # Otherwise discard a trailing comma, which adds no argument.
            else:
                repaired.append(char)
        index += 1
    return "".join(repaired)


def repair_tool_arguments(raw_arguments: Any, schema: Mapping[str, Any] | None = None) -> str | None:
    """Return valid JSON-object arguments, or None when repair would require guessing.

    Valid input is returned byte-for-byte. Repairs are limited to one surrounding
    Markdown fence, unescaped quotes/control characters in strings, and trailing
    commas. Missing values, single-quoted JSON, NaN, and truncated calls are rejected.
    """
    if isinstance(raw_arguments, dict):
        arguments = raw_arguments
        return (
            json.dumps(arguments, ensure_ascii=False)
            if schema is None or _schema_accepts_arguments(arguments, schema)
            else None
        )
    if not isinstance(raw_arguments, str):
        return None

    try:
        if _json_object(raw_arguments) is not None:
            return raw_arguments
    except (TypeError, ValueError, json.JSONDecodeError):
        pass

    candidate = raw_arguments.strip()
    fence = re.fullmatch(r"```(?:json)?\s*\n?(.*?)\n?```", candidate, re.DOTALL | re.IGNORECASE)
    if fence:
        candidate = fence.group(1)
    candidate = _repair_json_syntax(candidate)

    try:
        arguments = _json_object(candidate)
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    if arguments is None:
        return None
    if schema is not None and not _schema_accepts_arguments(arguments, schema):
        return None
    return json.dumps(arguments, ensure_ascii=False)


def malformed_arguments_message(tool_name: str) -> str:
    return json.dumps(
        f"Tool '{tool_name}' was not executed: invalid JSON arguments. "
        "Inspect the parameter schema, correct the syntax, and issue a new call. "
        "Do not repeat the identical malformed input."
    )


def make_tool_resilient(tool: FunctionTool) -> FunctionTool:
    """Return a resilient copy of a FunctionTool without mutating the original.

    The copy keeps the name, description, schema, guardrails, approval settings,
    timeout, and custom fields. The caller's tool object is never modified, so
    MCP connections and application-owned tools keep their original identity.
    """

    original_invoke = getattr(tool, "on_invoke_tool", None)
    if original_invoke is None:
        return tool
    if getattr(original_invoke, JSON_REPAIRED_MARKER, False):
        return tool

    async def invoke(context: Any, raw_arguments: str) -> Any:
        repaired = repair_tool_arguments(raw_arguments, tool.params_json_schema)
        if repaired is None:
            return malformed_arguments_message(tool.name)
        try:
            return await original_invoke(context, repaired)
        except Exception as exc:  # Tool failures must not terminate the agent turn.
            logger.exception("Tool %s failed", tool.name)
            return json.dumps(
                f"Tool '{tool.name}' failed ({type(exc).__name__}): {exc}. "
                "Inspect the error, correct the inputs if possible, and retry once; "
                "otherwise explain the blocker and stop."
            )

    setattr(invoke, JSON_REPAIRED_MARKER, True)
    return dataclasses.replace(tool, on_invoke_tool=invoke)


# ``resilient_tool`` is the preferred name; the old name remains for callers.
resilient_tool = make_tool_resilient


def sanitize_call_model_input(data: Any) -> Any:
    """``RunConfig.call_model_input_filter`` adapter used on every model call.

    This is a public SDK boundary, so Mindchan does not have to override a
    private model method to keep malformed historical tool calls away from a
    strict provider.
    """

    tools = getattr(getattr(data, "agent", None), "tools", ()) or ()
    data.model_data.input = sanitize_model_input(data.model_data.input, tools)
    return data.model_data


def _item_value(item: Any, key: str) -> Any:
    return item.get(key) if isinstance(item, Mapping) else getattr(item, key, None)


def _with_arguments(item: Any, arguments: str) -> Any:
    if isinstance(item, Mapping):
        return {**item, "arguments": arguments}
    model_copy = getattr(item, "model_copy", None)
    if callable(model_copy):
        return model_copy(update={"arguments": arguments})
    return item


def sanitize_model_input(input_items: Any, tools: Sequence[Any]) -> Any:
    """Repair function calls before replaying them to a strict provider.

    An unrepairable call becomes ``{}`` and, when it has no output yet, gains a
    corrective tool output. The stored session is not mutated. Existing outputs are
    preserved so completed side effects are never repeated or denied.
    """
    if not isinstance(input_items, list):
        return input_items

    schemas = {
        tool.name: tool.params_json_schema
        for tool in tools
        if isinstance(getattr(tool, "name", None), str)
        and isinstance(getattr(tool, "params_json_schema", None), Mapping)
    }
    output_call_ids = {
        _item_value(item, "call_id")
        for item in input_items
        if _item_value(item, "type") == "function_call_output"
    }

    sanitized: list[Any] = []
    for item in input_items:
        if _item_value(item, "type") != "function_call":
            sanitized.append(item)
            continue

        raw_arguments = _item_value(item, "arguments")
        tool_name = _item_value(item, "name") or "tool"
        repaired = repair_tool_arguments(raw_arguments, schemas.get(tool_name))
        if repaired == raw_arguments:
            sanitized.append(item)
            continue

        unrepairable = repaired is None
        sanitized.append(_with_arguments(item, repaired or "{}"))
        call_id = _item_value(item, "call_id")
        if unrepairable and call_id and call_id not in output_call_ids:
            sanitized.append(
                {
                    "type": "function_call_output",
                    "call_id": call_id,
                    "output": _UNREPAIRABLE_ARGUMENTS_MESSAGE,
                }
            )
    return sanitized
