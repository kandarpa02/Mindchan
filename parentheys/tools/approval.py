from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Awaitable, Callable, Generator, Literal


ApprovalHandler = Callable[[str, dict[str, Any], str], Awaitable[bool]]
PermissionMode = Literal["auto", "manual"]
_approval_handler: ContextVar[ApprovalHandler | None] = ContextVar(
    "parentheys_tool_approval_handler",
    default=None,
)
_permission_mode: ContextVar[PermissionMode] = ContextVar(
    "parentheys_tool_permission_mode",
    default="auto",
)


@contextmanager
def use_tool_permission_mode(
    mode: PermissionMode,
) -> Generator[None, None, None]:
    token = _permission_mode.set(mode)
    try:
        yield
    finally:
        _permission_mode.reset(token)


@contextmanager
def use_tool_approval_handler(
    handler: ApprovalHandler,
) -> Generator[None, None, None]:
    token = _approval_handler.set(handler)
    try:
        yield
    finally:
        _approval_handler.reset(token)


async def request_tool_approval(
    tool_name: str,
    arguments: dict[str, Any],
    description: str = "",
) -> bool:
    if _permission_mode.get() == "auto":
        return True

    handler = _approval_handler.get()
    if handler is None:
        raise PermissionError(
            "This action requires interactive approval in the Parentheys dashboard."
        )
    return await handler(tool_name, arguments, description)
