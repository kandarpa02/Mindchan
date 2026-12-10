from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any, Literal, TypeVar

from agents import FunctionTool
from pydantic import BaseModel

from .approval import request_tool_approval
from .resilience import repair_tool_arguments

ArgsT = TypeVar("ArgsT", bound=BaseModel)
RiskLevel = Literal["low", "medium", "high", "critical"]
logger = logging.getLogger(__name__)


def create_tool(
    name: str,
    description: str,
    schema: type[ArgsT],
    handler: Callable[[ArgsT], Awaitable[Any]],
    output_schema: dict[str, Any] | None = None,
    requires_approval: bool | Callable[[ArgsT], bool] = False,
    *,
    risk: RiskLevel = "low",
    target: str | Callable[[ArgsT], str] = "",
) -> FunctionTool:
    """Create a Mindchan tool from a Pydantic argument model and async handler.

    ``risk`` and ``target`` are passed to the interactive approval layer when
    ``requires_approval`` is true. They are ignored in auto mode, where the
    approval layer allows the action without prompting.
    """

    async def invoke(_ctx: Any, raw_arguments: str) -> str:
        try:
            repaired_arguments = repair_tool_arguments(
                raw_arguments,
                schema.model_json_schema(),
            )
            if repaired_arguments is None:
                return json.dumps(
                    f"Tool '{name}' was not executed: invalid JSON arguments. "
                    "Inspect the parameter schema, correct the syntax, and issue "
                    "a new call. Do not repeat the identical malformed input."
                )
            args = schema.model_validate_json(repaired_arguments)
            should_request_approval = (
                requires_approval(args)
                if callable(requires_approval)
                else requires_approval
            )
            if should_request_approval:
                resolved_target = target(args) if callable(target) else target
                if not await request_tool_approval(
                    name,
                    args.model_dump(mode="json"),
                    description,
                    risk=risk,
                    target=resolved_target,
                ):
                    return json.dumps(
                        f"User denied this {name.replace('_', ' ')} action."
                    )
            result = await handler(args)
            return json.dumps(result)
        except json.JSONDecodeError as exc:
            # Malformed JSON from the model — tell the model how to fix it.
            return json.dumps(
                f"Tool '{name}' failed to parse JSON input: {exc}. "
                "Send valid JSON matching the parameter schema and retry. "
                "This is a transient error; retry with corrected input."
            )
        except ValueError as exc:
            # Schema validation failed (e.g. missing required fields, wrong type).
            return json.dumps(
                f"Tool '{name}' could not validate input against its schema: {exc}. "
                "Check that all required fields are present with correct types, "
                "and retry. This is a transient error; retry with corrected input."
            )
        except Exception as exc:
            logger.exception("Tool %s failed", name)
            detail = str(exc).strip() or "No additional error details were provided."
            # Return a string so the turn continues; the model can inspect the error
            # and retry with fixed inputs (but not the identical call).
            return json.dumps(
                f"Tool '{name}' failed ({type(exc).__name__}): {detail}. "
                "Do not repeat the identical call. If you can fix the inputs "
                "(e.g. correct field values, types, or missing args) and retry, "
                "do so — otherwise explain the blocker clearly and stop."
            )

    return FunctionTool(
        name=name,
        description=description,
        params_json_schema=schema.model_json_schema(),
        on_invoke_tool=invoke,
        strict_json_schema=False,
        output_json_schema=output_schema,
    )
