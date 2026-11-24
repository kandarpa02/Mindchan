import json
import unittest
from typing import Any

from agents.tool_context import ToolContext
from pydantic import BaseModel

from orbit_agent.tools.approval import (
    use_tool_approval_handler,
    use_tool_permission_mode,
)
from orbit_agent.tools.tools_registry import create_tool


class ActionArgs(BaseModel):
    action: str


class ToolApprovalTests(unittest.IsolatedAsyncioTestCase):
    async def test_auto_mode_runs_sensitive_tool_without_approval_handler(self):
        calls = []

        async def handler(args):
            calls.append(args.action)
            return "completed"

        tool = create_tool(
            "change_state",
            "Change state",
            ActionArgs,
            handler,
            requires_approval=True,
        )

        context = ToolContext[Any](
            context={},
            tool_name="change_state",
            tool_call_id="test-call",
            tool_arguments='{"action":"write"}',
        )
        result = await tool.on_invoke_tool(context, '{"action":"write"}')

        self.assertEqual(json.loads(result), "completed")
        self.assertEqual(calls, ["write"])

    async def test_manual_mode_fails_closed_without_approval_handler(self):
        async def handler(_args):
            self.fail("Sensitive handler ran without manual approval.")

        tool = create_tool(
            "change_state",
            "Change state",
            ActionArgs,
            handler,
            requires_approval=True,
        )
        context = ToolContext[Any](
            context={},
            tool_name="change_state",
            tool_call_id="test-call",
            tool_arguments='{"action":"write"}',
        )
        with use_tool_permission_mode("manual"):
            with self.assertLogs("orbit_agent.tools.tools_registry", level="ERROR"):
                result = await tool.on_invoke_tool(context, '{"action":"write"}')

        self.assertIn("PermissionError", json.loads(result))

    async def test_denial_prevents_sensitive_handler_from_running(self):
        calls = []

        async def handler(args):
            calls.append(args.action)
            return "completed"

        async def deny(tool_name, arguments, description):
            self.assertEqual(tool_name, "change_state")
            self.assertEqual(arguments, {"action": "write"})
            self.assertEqual(description, "Change state")
            return False

        tool = create_tool(
            "change_state",
            "Change state",
            ActionArgs,
            handler,
            requires_approval=True,
        )
        context = ToolContext[Any](
            context={},
            tool_name="change_state",
            tool_call_id="test-call",
            tool_arguments='{"action":"write"}',
        )
        with (
            use_tool_permission_mode("manual"),
            use_tool_approval_handler(deny),
        ):
            result = await tool.on_invoke_tool(context, '{"action":"write"}')

        self.assertIn("denied", json.loads(result))
        self.assertEqual(calls, [])

    async def test_approval_runs_only_the_requested_tool_call(self):
        calls = []

        async def handler(args):
            calls.append(args.action)
            return "completed"

        async def approve(tool_name, arguments, description):
            self.assertEqual(tool_name, "change_state")
            self.assertEqual(arguments, {"action": "write"})
            self.assertEqual(description, "Change state")
            return True

        tool = create_tool(
            "change_state",
            "Change state",
            ActionArgs,
            handler,
            requires_approval=True,
        )
        context = ToolContext[Any](
            context={},
            tool_name="change_state",
            tool_call_id="test-call",
            tool_arguments='{"action":"write"}',
        )
        with (
            use_tool_permission_mode("manual"),
            use_tool_approval_handler(approve),
        ):
            result = await tool.on_invoke_tool(context, '{"action":"write"}')

        self.assertEqual(json.loads(result), "completed")
        self.assertEqual(calls, ["write"])

    async def test_handler_failure_is_returned_without_raising(self):
        async def handler(args):
            raise RuntimeError("operation failed")

        tool = create_tool(
            "change_state",
            "Change state",
            ActionArgs,
            handler,
        )
        context = ToolContext[Any](
            context={},
            tool_name="change_state",
            tool_call_id="test-call",
            tool_arguments='{"action":"write"}',
        )

        with self.assertLogs("orbit_agent.tools.tools_registry", level="ERROR"):
            result = await tool.on_invoke_tool(context, '{"action":"write"}')

        failure = json.loads(result)
        self.assertIn("Tool 'change_state' failed (RuntimeError)", failure)
        self.assertIn("The requested action did not complete", failure)
