import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mindchan.tools.python_task import _task_environment
from mindchan.tools.system import ReadFileArgs, WriteFileArgs, read_file, validate_command, write_file
from mindchan.tools.web.security import validate_browser_url
from mindchan.workspace.paths import database_root, is_protected_path


class WorkspaceSecurityTests(unittest.IsolatedAsyncioTestCase):
    async def test_file_tools_and_commands_cannot_access_database_root(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp)
            protected = database_root(workspace) / "users" / "database.sqlite3"
            protected.parent.mkdir(parents=True)
            protected.write_text("private", encoding="utf-8")
            with patch("mindchan.tools.system.WORKSPACE", workspace):
                with self.assertRaises(PermissionError):
                    await read_file(ReadFileArgs(path=str(protected)))
                with self.assertRaises(PermissionError):
                    await write_file(WriteFileArgs(path=str(protected), content="changed"))
                with self.assertRaises(PermissionError):
                    validate_command(["python", str(protected)])
                with self.assertRaises(PermissionError):
                    validate_command(["sqlite3", "anything.sqlite3"])
            self.assertEqual(protected.read_text(encoding="utf-8"), "private")

    def test_root_must_be_inside_workspace(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.dict(os.environ, {"MINDCHAN_WORKSPACE_DB_ROOT": str(root / "outside")}):
                with self.assertRaises(ValueError):
                    database_root(root / "workspace")

    def test_python_guard_blocks_sqlite_and_file_access(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp)
            root = database_root(workspace)
            target = root / "protected.sqlite3"
            sqlite3.connect(target).close()
            environment = _task_environment(temp, workspace / "venv", workspace)
            script = (
                "import sqlite3\n"
                "try:\n"
                f" sqlite3.connect({str(target)!r})\n"
                "except PermissionError:\n"
                " print('SQLITE_BLOCKED')\n"
                "else:\n"
                " raise SystemExit('SQLite bypass succeeded')\n"
                "try:\n"
                f" open({str(target)!r}, 'rb')\n"
                "except PermissionError:\n"
                " print('FILE_BLOCKED')\n"
                "else:\n"
                " raise SystemExit('File bypass succeeded')\n"
            )
            result = subprocess.run(
                [sys.executable, "-c", script], env=environment,
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("SQLITE_BLOCKED", result.stdout)
            self.assertIn("FILE_BLOCKED", result.stdout)

    async def test_browser_file_url_cannot_access_database_root(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp)
            target = database_root(workspace) / "private.txt"
            target.write_text("private", encoding="utf-8")
            with self.assertRaises(PermissionError):
                await validate_browser_url(target.as_uri(), workspace)


if __name__ == "__main__":
    unittest.main()
