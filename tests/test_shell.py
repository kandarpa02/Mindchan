import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mindchan.tools.approval import use_tool_approval_handler, use_tool_permission_mode
from mindchan.tools.shell import ShellArgs, run_shell, shell_invocation
from mindchan.tools.tools_registry import get_system_tools


class ShellTests(unittest.IsolatedAsyncioTestCase):
    def test_shell_is_the_registered_host_command_tool(self):
        tools = get_system_tools()
        names = {tool.name for tool in tools}
        self.assertIn("shell", names)
        self.assertNotIn("execute_command", names)
        shell = next(tool for tool in tools if tool.name == "shell")
        self.assertEqual(shell.params_json_schema["properties"]["command"]["type"], "string")
        self.assertIn("PowerShell", shell.description)

    @unittest.skipUnless(os.name == "nt", "Windows native shell")
    async def test_powershell_supports_chaining_variables_pipes_and_external_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "nested"
            command = (
                "$value = 'mindchan'; New-Item -ItemType Directory -Path 'nested' -Force | Out-Null; "
                "$value.ToUpper() | Out-File -FilePath 'nested/result.txt' -Encoding utf8; "
                "Get-Content 'nested/result.txt'"
            )
            result = await run_shell(ShellArgs(command=command, workdir=directory))
            self.assertIn("exit code 0", result)
            self.assertIn("MINDCHAN", result)
            self.assertEqual(target.joinpath("result.txt").read_text(encoding="utf-8-sig").strip(), "MINDCHAN")

    @unittest.skipUnless(os.name == "nt", "Windows native shell")
    async def test_default_workdir_uses_mindchan_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"MINDCHAN_WORKSPACE": directory}):
                result = await run_shell(ShellArgs(command="Get-Location"))
            self.assertIn(str(Path(directory).resolve()), result)

    async def test_explicit_workdir_does_not_require_workspace_containment(self):
        with tempfile.TemporaryDirectory() as directory:
            # Python is not a shell built-in, so an executable command demonstrates
            # that no allowlist or workspace path policy blocks the host program.
            executable = f'"{sys.executable}"'
            if os.name == "nt":
                executable = f"& {executable}"
            result = await run_shell(
                ShellArgs(command=f'{executable} -c "print(40 + 2)"', workdir=directory)
            )
            self.assertIn("exit code 0", result)
            self.assertIn("42", result)

    async def test_timeout_terminates_shell(self):
        command = f'"{sys.executable}" -c "import time; time.sleep(20)"'
        if os.name == "nt":
            command = f"& {command}"
        result = await run_shell(ShellArgs(command=command, timeout=1))
        self.assertIn("timed out", result)
        self.assertIn("terminated", result)

    async def test_manual_mode_can_deny_before_execution(self):
        shell = next(tool for tool in get_system_tools() if tool.name == "shell")

        async def deny(*args):
            return False

        with (
            use_tool_permission_mode("manual"),
            use_tool_approval_handler(deny),
        ):
            result = await shell.on_invoke_tool(None, '{"command":"Get-Location"}')
        self.assertIn("denied", json.loads(result).lower())

    def test_windows_uses_powershell_not_cmd(self):
        if os.name != "nt":
            self.skipTest("Windows native shell")
        command = shell_invocation("Get-Location")
        self.assertIn("powershell", Path(command[0]).name.lower())
        self.assertEqual(command[-2:], ["-Command", "Get-Location"])
        self.assertNotIn("cmd.exe", command)


if __name__ == "__main__":
    unittest.main()
