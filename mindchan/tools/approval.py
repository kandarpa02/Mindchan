from __future__ import annotations

import inspect
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Awaitable, Callable, Generator, Literal


ApprovalHandler = Callable[..., Awaitable[bool]]
PermissionMode = Literal["auto", "manual"]
MediumRiskPolicy = Literal["auto", "manual"]
_approval_handler: ContextVar[ApprovalHandler | None] = ContextVar(
    "mindchan_tool_approval_handler",
    default=None,
)
_permission_mode: ContextVar[PermissionMode] = ContextVar(
    "mindchan_tool_permission_mode",
    default="auto",
)
_medium_risk_policy: ContextVar[MediumRiskPolicy] = ContextVar(
    "mindchan_medium_risk_policy",
    default="manual",
)
# Track explicit scopes so a nested default (for example from MindchanClient)
# never overrides settings that an outer call already installed.
_permission_mode_set: ContextVar[bool] = ContextVar(
    "mindchan_tool_permission_mode_set",
    default=False,
)
_medium_risk_policy_set: ContextVar[bool] = ContextVar(
    "mindchan_medium_risk_policy_set",
    default=False,
)
_approval_handler_set: ContextVar[bool] = ContextVar(
    "mindchan_tool_approval_handler_set",
    default=False,
)


@contextmanager
def use_tool_permission_mode(
    mode: PermissionMode,
) -> Generator[None, None, None]:
    token = _permission_mode.set(mode)
    flag = _permission_mode_set.set(True)
    try:
        yield
    finally:
        _permission_mode_set.reset(flag)
        _permission_mode.reset(token)


@contextmanager
def use_medium_risk_policy(
    policy: MediumRiskPolicy,
) -> Generator[None, None, None]:
    token = _medium_risk_policy.set(policy)
    flag = _medium_risk_policy_set.set(True)
    try:
        yield
    finally:
        _medium_risk_policy_set.reset(flag)
        _medium_risk_policy.reset(token)


def get_tool_permission_mode() -> PermissionMode:
    return _permission_mode.get()


def get_medium_risk_policy() -> MediumRiskPolicy:
    return _medium_risk_policy.get()


def has_tool_permission_mode() -> bool:
    """Whether an outer scope explicitly set a permission mode."""

    return _permission_mode_set.get()


def has_medium_risk_policy() -> bool:
    """Whether an outer scope explicitly set a medium-risk policy."""

    return _medium_risk_policy_set.get()


def has_tool_approval_handler() -> bool:
    """Whether an outer scope explicitly set an approval handler."""

    return _approval_handler_set.get()


@contextmanager
def use_tool_approval_handler(
    handler: ApprovalHandler,
) -> Generator[None, None, None]:
    token = _approval_handler.set(handler)
    flag = _approval_handler_set.set(True)
    try:
        yield
    finally:
        _approval_handler_set.reset(flag)
        _approval_handler.reset(token)


async def request_interactive_tool_approval(request: Any) -> bool:
    """Request a human decision, even when ordinary tools are in auto mode."""
    handler = _approval_handler.get()
    if handler is None:
        raise PermissionError(
            "This action requires interactive approval in the Mindchan dashboard."
        )
    # Preserve the original three-argument handler contract for integrations.
    if len(inspect.signature(handler).parameters) >= 3:
        return await handler(request.operation, request.parameters, request.impact)
    return await handler(request)


async def request_tool_approval(
    tool_name: str,
    arguments: dict[str, Any],
    description: str = "",
    *,
    risk: Literal["low", "medium", "high", "critical"] = "low",
    target: str = "",
    impact: str = "",
    force: bool = False,
) -> bool:
    if _permission_mode.get() == "auto" and not force:
        return True
    # Imported lazily to avoid a module cycle.
    from ..approvals.manager import ApprovalRequest, iso_time, parameters_hash, utc_now
    from datetime import timedelta
    now = utc_now()
    request = ApprovalRequest(
        id="external-" + __import__("uuid").uuid4().hex,
        user_id="external",
        session_id=None,
        operation=tool_name,
        target=target,
        parameters=arguments,
        parameters_hash=parameters_hash(arguments),
        risk=risk,
        impact=impact or description,
        created_at=iso_time(now),
        expires_at=iso_time(now + timedelta(minutes=5)),
    )
    return await request_interactive_tool_approval(request)
