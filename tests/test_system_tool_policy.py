import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mindchan.tools.approval import use_tool_approval_handler
from mindchan.tools.system import (
    CreateDirectoryArgs,
    create_directory,
    validate_command,
)
from mindchan.tools.tools_registry import get_system_tools


class SystemToolPolicyTests(unittest.IsolatedAsyncioTestCase):
    def test_create_directory_is_registered(self):
        names = [tool.name for tool in get_system_tools()]

        self.assertIn("create_directory", names)

    async def test_create_directory_creates_nested_workspace_path(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir)
            with patch("mindchan.tools.system.WORKSPACE", workspace):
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

    async def test_shell_reports_invalid_working_directory(self):
        tool = next(
            tool for tool in get_system_tools()
            if tool.name == "shell"
        )

        async def approve(*_args):
            return True

        with use_tool_approval_handler(approve):
            result = await tool.on_invoke_tool(
                None,
                '{"command":"Get-Location","workdir":"does-not-exist"}',
            )

        failure = json.loads(result)
        self.assertIn("invalid working directory", failure)
