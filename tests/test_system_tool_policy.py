import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from orbit_agent.tools.approval import use_tool_approval_handler
from orbit_agent.tools.system import (
    CreateDirectoryArgs,
    create_directory,
    validate_command,
)
from orbit_agent.tools.tools_registry import get_system_tools


class SystemToolPolicyTests(unittest.IsolatedAsyncioTestCase):
    def test_create_directory_is_registered(self):
        names = [tool.name for tool in get_system_tools()]

        self.assertIn("create_directory", names)

    async def test_create_directory_creates_nested_workspace_path(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir)
            with patch("orbit_agent.tools.system.WORKSPACE", workspace):
                result = await create_directory(
                    CreateDirectoryArgs(path="kanban-app/src/components")
                )

            expected_path = Path("kanban-app") / "src" / "components"
            self.assertEqual(result, f"Created directory: {expected_path}")
            self.assertTrue((workspace / "kanban-app" / "src" / "components").is_dir())

    def test_execute_command_rejects_filesystem_mutators(self):
        for command in (
            ["mkdir", "-p", "kanban-app"],
            ["rm", "-rf", "kanban-app"],
            ["move", "old", "new"],
        ):
            with self.subTest(command=command):
                with self.assertRaisesRegex(
                    PermissionError,
                    "Use write_file, patch_file, delete_file, create_directory",
                ):
                    validate_command(command)

    async def test_execute_command_failure_recommends_system_tool(self):
        tool = next(
            tool for tool in get_system_tools()
            if tool.name == "execute_command"
        )

        async def approve(*_args):
            return True

        with use_tool_approval_handler(approve):
            with self.assertLogs(
                "orbit_agent.tools.tools_registry",
                level="ERROR",
            ):
                result = await tool.on_invoke_tool(
                    None,
                    '{"command":["mkdir","-p","kanban-app"],"timeout":30}',
                )

        failure = json.loads(result)
        self.assertIn("cannot be used to change workspace files", failure)
        self.assertIn("create_directory", failure)
        self.assertIn("Do not retry the same operation", failure)
