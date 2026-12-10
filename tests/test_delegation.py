import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from pydantic import BaseModel

from mindchan.agents.delegation import DelegationManager, build_delegate_tool
from mindchan.tools.base import create_tool


class EmptyArgs(BaseModel):
    pass


def _tool(name: str):
    async def handler(_args: EmptyArgs):
        return name

    return create_tool(name, f"{name} tool", EmptyArgs, handler)


class DelegationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tools = [
            _tool(name)
            for name in (
                "read_file",
                "search_files",
                "web",
                "shell",
                "write_file",
                "todo_write",
            )
        ]
        self.manager = DelegationManager(model="model", tools=self.tools)

    def test_default_tool_allowlist_is_read_only(self):
        names = {tool.name for tool in self.manager.select_tools(None)}
        self.assertEqual(
            names,
            {"read_file", "search_files", "web", "todo_write"},
        )
        self.assertNotIn("shell", names)
        self.assertNotIn("write_file", names)

    def test_explicit_tools_are_honored(self):
        names = {tool.name for tool in self.manager.select_tools(["shell", "read_file"])}
        self.assertEqual(names, {"shell", "read_file"})

    def test_unknown_tool_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unknown or unavailable"):
            self.manager.select_tools(["does_not_exist"])

    async def test_child_agent_is_isolated_and_bounded(self):
        captured = {}

        async def fake_run(agent, task, max_turns):
            captured["agent"] = agent
            captured["task"] = task
            captured["max_turns"] = max_turns
            return SimpleNamespace(final_output="reviewed", new_items=[1, 2])

        with patch("mindchan.agents.delegation.Runner.run", fake_run):
            result = await self.manager.run(
                "Review the installer for path traversal",
                tools=["read_file", "search_files"],
                max_turns=4,
            )

        self.assertEqual(result["result"], "reviewed")
        self.assertEqual(result["turns"], 2)
        self.assertEqual(captured["max_turns"], 4)
        self.assertEqual(
            {tool.name for tool in captured["agent"].tools},
            {"read_file", "search_files"},
        )

    async def test_depth_and_turn_limits(self):
        with self.assertRaisesRegex(ValueError, "depth"):
            await self.manager.run("task", depth=2)
        with self.assertRaisesRegex(ValueError, "max_turns"):
            await self.manager.run("task", max_turns=99)

    async def test_delegate_tool_invokes_manager(self):
        async def fake_run(agent, task, max_turns):
            return SimpleNamespace(final_output=f"done: {task}", new_items=[])

        tool = build_delegate_tool(self.manager)
        with patch("mindchan.agents.delegation.Runner.run", fake_run):
            result = json.loads(
                await tool.on_invoke_tool(
                    None,
                    json.dumps({"task": "check release", "tools": ["read_file"]}),
                )
            )
        self.assertEqual(result["result"], "done: check release")


if __name__ == "__main__":
    unittest.main()
