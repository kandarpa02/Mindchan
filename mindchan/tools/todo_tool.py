from __future__ import annotations

import contextvars
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field
from agents import FunctionTool, RunContextWrapper


# ============================================================
# CONFIGURATION
# ============================================================

TodoStatus = Literal["pending", "in_progress", "completed"]
TodoPriority = Literal["high", "medium", "low"]

DEFAULT_SESSION = "__default__"

_current_session_id: contextvars.ContextVar[str] = contextvars.ContextVar(
    "mindchan_session_id", default=DEFAULT_SESSION
)


def set_session_id(session_id: str) -> contextvars.Token[str]:
    """Set the session ID for the current async context.

    Use from the dashboard before running the agent:
        token = set_session_id(chat_id)
        try:
            async for event in result.stream():
                ...
        finally:
            reset_session_id(token)
    """
    return _current_session_id.set(session_id)


def reset_session_id(token: contextvars.Token[str]) -> None:
    _current_session_id.reset(token)


# ============================================================
# STATE
# ============================================================

@dataclass
class TodoItem:
    content: str
    status: TodoStatus
    priority: TodoPriority


@dataclass
class TodoState:
    items: list[TodoItem] = field(default_factory=list)


class TodoManager:
    """Per-session todo store."""

    def __init__(self) -> None:
        self.sessions: dict[str, TodoState] = {}

    def state(self, session_id: str) -> TodoState:
        return self.sessions.setdefault(session_id, TodoState())

    def write(self, session_id: str, items: list[TodoItem]) -> None:
        self.sessions[session_id] = TodoState(items=items)

    def read(self, session_id: str) -> list[TodoItem]:
        return list(self.state(session_id).items)

    def clear(self, session_id: str | None = None) -> None:
        if session_id is None:
            self.sessions.clear()
        else:
            self.sessions.pop(session_id, None)


todo_manager = TodoManager()


def _resolve_session_id(ctx: RunContextWrapper[Any]) -> str:
    """Resolve the current session ID from context or contextvar."""
    context = getattr(ctx, "context", None)
    if context is not None:
        sid = getattr(context, "session_id", None)
        if sid:
            return sid
    return _current_session_id.get()


# ============================================================
# ARGUMENT SCHEMA
# ============================================================

class TodoItemArgs(BaseModel):
    content: str = Field(..., min_length=1)
    status: TodoStatus = "pending"
    priority: TodoPriority = "medium"


class TodoWriteArgs(BaseModel):
    items: list[TodoItemArgs]


# ============================================================
# HANDLER
# ============================================================

def _validate_items(items: list[TodoItemArgs]) -> str | None:
    in_progress = sum(1 for i in items if i.status == "in_progress")
    if in_progress > 1:
        return "At most one item can be in_progress at a time."
    return None


async def todo_write_handler(ctx: RunContextWrapper[Any], raw: str) -> str:
    try:
        args = TodoWriteArgs.model_validate_json(raw)
    except Exception as exc:
        return f"Invalid arguments: {exc}"

    err = _validate_items(args.items)
    if err:
        return f"ERROR: {err}"

    items = [
        TodoItem(content=i.content, status=i.status, priority=i.priority)
        for i in args.items
    ]

    session_id = _resolve_session_id(ctx)
    todo_manager.write(session_id, items)

    if not items:
        return "Todo list cleared."

    lines = [f"- [{i.status}] ({i.priority}) {i.content}" for i in items]
    return "Todo list updated:\n" + "\n".join(lines)


# ============================================================
# TOOL REGISTRATION
# ============================================================

todo_write = FunctionTool(
    name="todo_write",
    description=(
        "Update the todo list for the current coding task. Pass the FULL list "
        "every call; this replaces the previous list entirely. Use for "
        "non-trivial tasks (3+ steps or 2+ files) to plan and track progress. "
        "Each item needs: content (short imperative description), status "
        "('pending' | 'in_progress' | 'completed'), and priority "
        "('high' | 'medium' | 'low'). Keep at most one item in_progress at a "
        "time. Mark an item completed only after it is verified, not when you "
        "start it. Skip the list for one-shot edits."
    ),
    params_json_schema=TodoWriteArgs.model_json_schema(),
    on_invoke_tool=todo_write_handler,
    strict_json_schema=False,
)
