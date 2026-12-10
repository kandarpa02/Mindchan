"""Bounded, isolated subtask delegation."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import Any

from agents import Agent, Runner

DEFAULT_MAX_TURNS = 6
MAX_CHILD_TURNS = 20
DEFAULT_CONCURRENCY = 2
MAX_DEPTH = 1
DEFAULT_TOOL_ALLOWLIST = {
    "read_file",
    "list_directory",
    "search_files",
    "web",
    "load_skill",
    "search_history",
    "todo_write",
}
SUBAGENT_INSTRUCTIONS = (
    "You are a focused Mindchan subagent. Complete the single task you were "
    "given, using only your available tools. Do not ask the user questions. "
    "Return a concise result with the evidence or paths that support it. If the "
    "task cannot be completed, state the blocker precisely."
)


class DelegationManager:
    """Run isolated child agents with filtered tools and bounded turns."""

    def __init__(
        self,
        model: Any,
        tools: Sequence[Any],
        *,
        max_depth: int = MAX_DEPTH,
        concurrency: int = DEFAULT_CONCURRENCY,
    ) -> None:
        self.model = model
        self.parent_tools = [
            tool for tool in tools if getattr(tool, "name", None) != "delegate_task"
        ]
        self.max_depth = max_depth
        self._semaphore = asyncio.Semaphore(max(1, concurrency))

    def select_tools(self, names: Sequence[str] | None) -> list[Any]:
        by_name = {
            tool.name: tool
            for tool in self.parent_tools
            if isinstance(getattr(tool, "name", None), str)
        }
        explicit = names is not None
        requested = set(names) if explicit else set(DEFAULT_TOOL_ALLOWLIST)
        requested.discard("delegate_task")
        selected = [by_name[name] for name in sorted(requested) if name in by_name]
        missing = requested - by_name.keys()
        if explicit and missing:
            raise ValueError(
                "Unknown or unavailable delegation tools: "
                + ", ".join(sorted(missing))
            )
        if not selected:
            raise ValueError("No tools were selected for the delegated task.")
        return selected

    async def run(
        self,
        task: str,
        *,
        tools: Sequence[str] | None = None,
        max_turns: int = DEFAULT_MAX_TURNS,
        depth: int = 1,
    ) -> dict:
        if not task.strip():
            raise ValueError("Delegated task cannot be empty.")
        if depth > self.max_depth:
            raise ValueError("Delegation depth exceeded; complete the task yourself.")
        if max_turns < 1 or max_turns > MAX_CHILD_TURNS:
            raise ValueError(
                f"max_turns must be between 1 and {MAX_CHILD_TURNS} for a subagent."
            )
        child = Agent(
            name="Mindchan subagent",
            model=self.model,
            instructions=SUBAGENT_INSTRUCTIONS,
            tools=self.select_tools(tools),
        )
        async with self._semaphore:
            result = await Runner.run(child, task, max_turns=max_turns)
        return {
            "task": task,
            "result": result.final_output,
            "turns": len(getattr(result, "new_items", []) or []),
        }


def build_delegate_tool(manager: DelegationManager):
    from pydantic import BaseModel, Field

    from ..tools.base import create_tool

    class DelegateArgs(BaseModel):
        task: str = Field(
            min_length=1,
            max_length=4000,
            description="A self-contained task with the context needed to do it.",
        )
        tools: list[str] | None = Field(
            default=None,
            description=(
                "Tool names the child may use. Omit for a safe read-only set. "
                "Only include a mutating tool when the task truly needs it."
            ),
        )
        max_turns: int = Field(default=DEFAULT_MAX_TURNS, ge=1, le=MAX_CHILD_TURNS)

    async def delegate(args: DelegateArgs) -> dict:
        return await manager.run(
            args.task,
            tools=args.tools,
            max_turns=args.max_turns,
        )

    return create_tool(
        "delegate_task",
        (
            "Delegate one bounded, self-contained subtask to an isolated child "
            "agent. The child gets a filtered tool set, fresh conversation history, "
            "and a turn limit; it cannot delegate further. Use it for independent "
            "research or review that would otherwise flood this conversation. "
            "The parent remains responsible for consequential actions and must "
            "verify the child's result before relying on it."
        ),
        DelegateArgs,
        delegate,
    )


__all__ = [
    "DEFAULT_TOOL_ALLOWLIST",
    "DelegationManager",
    "MAX_CHILD_TURNS",
    "build_delegate_tool",
]
