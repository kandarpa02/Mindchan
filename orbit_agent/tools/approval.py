from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Awaitable, Callable, Generator


ApprovalHandler = Callable[[str, dict[str, Any], str], Awaitable[bool]]
_approval_handler: ContextVar[ApprovalHandler | None] = ContextVar(
    "orbit_tool_approval_handler",
    default=None,
)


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
    handler = _approval_handler.get()
    if handler is None:
        raise PermissionError(
            "This action requires interactive approval in the Orbit dashboard."
        )
    return await handler(tool_name, arguments, description)
