import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from mindchan.agents.storage import SQLiteStore
from mindchan.cli import (
    _dashboard_loop_factory,
    _handle_expected_windows_disconnect,
    app,
)
from mindchan.mcp import MCPManager


class CliTests(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()

    def test_expected_windows_disconnect_is_ignored(self):
        loop = unittest.mock.Mock()
        loop._proactor = object()
        error = ConnectionResetError(10054, "connection reset")
        error.winerror = 10054
        context = {
            "message": "Fatal error on transport: socket shutdown failed",
            "exception": error,
            "protocol": object(),
            "transport": object(),
        }

        _handle_expected_windows_disconnect(loop, context)

        loop.default_exception_handler.assert_not_called()

    def test_proactor_connection_lost_callback_is_ignored(self):
        loop = unittest.mock.Mock()
        loop._proactor = object()
        error = ConnectionResetError(10054, "connection reset")
        error.winerror = 10054
        context = {
            "message": (
                "Exception in callback "
                "_ProactorBasePipeTransport._call_connection_lost(None)"
            ),
            "exception": error,
        }

        _handle_expected_windows_disconnect(loop, context)

        loop.default_exception_handler.assert_not_called()

    def test_windows_abort_disconnect_is_ignored(self):
        loop = unittest.mock.Mock()
        loop._proactor = object()
        error = ConnectionAbortedError(10053, "connection aborted")
        error.winerror = 10053
        context = {"message": "Fatal error on transport", "exception": error}

        _handle_expected_windows_disconnect(loop, context)

        loop.default_exception_handler.assert_not_called()

    def test_unrelated_windows_connection_errors_are_reported(self):
        loop = unittest.mock.Mock()
        loop._proactor = object()
        error = ConnectionResetError(10054, "connection reset")
        error.winerror = 10054
        context = {"message": "Unrelated failure", "exception": ValueError("boom")}

        _handle_expected_windows_disconnect(loop, context)

        loop.default_exception_handler.assert_called_once_with(context)

    def test_expected_windows_disconnect_is_not_ignored_on_other_loops(self):
        loop = unittest.mock.Mock()
        loop._proactor = None
        error = ConnectionResetError(10054, "connection reset")
        error.winerror = 10054
        context = {
            "message": "Fatal error on transport",
            "exception": error,
            "protocol": object(),
            "transport": object(),
        }

        _handle_expected_windows_disconnect(loop, context)

        loop.default_exception_handler.assert_called_once_with(context)

    def test_unrelated_loop_errors_are_reported(self):
        loop = unittest.mock.Mock()
        context = {"message": "Task exception was never retrieved"}

        _handle_expected_windows_disconnect(loop, context)

        loop.default_exception_handler.assert_called_once_with(context)

    def test_dashboard_loop_factory_preserves_uvicorn_loop_policy(self):
        loop = _dashboard_loop_factory()

        try:
            self.assertIs(
                loop.get_exception_handler(), _handle_expected_windows_disconnect
            )
            if sys.platform == "win32":
                self.assertEqual(type(loop).__name__, "ProactorEventLoop")
        finally:
            loop.close()

    def test_help_lists_reset_and_dashboard_commands(self):
        result = self.runner.invoke(app, ["--help"])

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("--reset", result.output)
        self.assertIn("dashboard", result.output)
        self.assertIn("mcp", result.output)
        self.assertIn("mcp-list", result.output)
        self.assertIn("skills", result.output)

    def test_skills_cli_install_list_and_remove(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            source.joinpath("SKILL.md").write_text(
                "---\nname: cli-check\ndescription: Verify CLI installation.\n---\n\nRun checks.\n",
                encoding="utf-8",
            )
            with patch.dict("os.environ", {"MINDCHAN_SKILLS_DIR": str(root / "installed")}):
                installed = self.runner.invoke(app, ["skills", "add", str(source)])
                self.assertEqual(installed.exit_code, 0, installed.output)
                self.assertTrue((root / "installed" / "cli-check" / "SKILL.md").is_file())
                listed = self.runner.invoke(app, ["skills", "list"])
                self.assertIn("cli-check", listed.output)
                removed = self.runner.invoke(app, ["skills", "remove", "cli-check"])
                self.assertEqual(removed.exit_code, 0, removed.output)
                self.assertFalse((root / "installed" / "cli-check").exists())

    def test_dashboard_defaults_to_localhost(self):
        with (
            patch("mindchan.cli.create_app") as create,
            patch("mindchan.cli.uvicorn.Server") as server_class,
        ):
            result = self.runner.invoke(app, ["dashboard", "--no-open"])

        self.assertEqual(result.exit_code, 0, result.output)
        create.assert_called_once_with(allow_remote=False)
        config = server_class.call_args.args[0]
        self.assertEqual(config.host, "127.0.0.1")
        self.assertEqual(config.port, 3940)
        server_class.return_value.run.assert_called_once_with()

    def test_dashboard_host_option_enables_lan_binding(self):
        with (
            patch("mindchan.cli.create_app") as create,
            patch("mindchan.cli.uvicorn.Server") as server_class,
        ):
            result = self.runner.invoke(
                app,
                ["dashboard", "--host", "0.0.0.0", "--port", "3940", "--no-open"],
            )

        self.assertEqual(result.exit_code, 0, result.output)
        create.assert_called_once_with(allow_remote=True)
        config = server_class.call_args.args[0]
        self.assertEqual(config.host, "0.0.0.0")
        self.assertEqual(config.port, 3940)
        self.assertIn("http://127.0.0.1:3940", result.output)
        self.assertIn("LAN mode", result.output)

    def test_mcp_add_supports_claude_style_command(self):
        with tempfile.TemporaryDirectory() as directory:
            config_dir = Path(directory) / "installed"
            with patch.dict("os.environ", {"MINDCHAN_MCP_CONFIG_DIR": str(config_dir)}):
                result = self.runner.invoke(app, [
                    "mcp", "add", "sculta", "--",
                    "npx", "-y", "-p", "sculta-3d", "sculta-mcp",
                ])
            self.assertEqual(result.exit_code, 0, result.output)
            saved = json.loads((config_dir / "mcp.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["mcpServers"]["sculta"], {
                "command": "npx",
                "args": ["-y", "-p", "sculta-3d", "sculta-mcp"],
                "env": {},
                "enabled": True,
                "timeout": 30.0,
            })

    def test_mcp_add_rejects_duplicate_and_requires_command(self):
        with tempfile.TemporaryDirectory() as directory:
            config_dir = Path(directory) / "installed"
            with patch.dict("os.environ", {"MINDCHAN_MCP_CONFIG_DIR": str(config_dir)}):
                first = self.runner.invoke(app, ["mcp", "add", "sculta", "--", "npx", "-y"])
                duplicate = self.runner.invoke(app, ["mcp", "add", "sculta", "--", "node"])
                missing = self.runner.invoke(app, ["mcp", "add", "empty"])
                replaced = self.runner.invoke(app, [
                    "mcp", "add", "sculta", "--overwrite", "--", "node", "-y",
                ])
            self.assertEqual(first.exit_code, 0, first.output)
            self.assertNotEqual(duplicate.exit_code, 0)
            self.assertIn("already configured", duplicate.output)
            self.assertNotEqual(missing.exit_code, 0)
            self.assertIn("Provide the executable", missing.output)
            self.assertEqual(replaced.exit_code, 0, replaced.output)
            saved = json.loads((config_dir / "mcp.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["mcpServers"]["sculta"]["command"], "node")

    def test_mcp_imports_one_config_using_its_filename_as_default_name(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "filesystem.json"
            source.write_text(
                json.dumps({"command": "npx", "args": ["-y", "server-package"]}),
                encoding="utf-8",
            )
            config_dir = root / "installed"

            with patch.dict(
                "os.environ",
                {"MINDCHAN_MCP_CONFIG_DIR": str(config_dir)},
            ):
                result = self.runner.invoke(app, ["mcp", str(source)])

            self.assertEqual(result.exit_code, 0, result.output)
            self.assertIn("Added MCP server 'filesystem'", result.output)
            self.assertEqual(
                [config.name for config in MCPManager(config_dir).load_configs()],
                ["filesystem"],
            )

    def test_mcp_imports_claude_style_config(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "claude.json"
            source.write_text(json.dumps({
                "mcpServers": {"sculta": {
                    "command": "npx",
                    "args": ["-y", "-p", "sculta-3d", "sculta-mcp"],
                }}
            }), encoding="utf-8")
            config_dir = root / "installed"
            with patch.dict("os.environ", {"MINDCHAN_MCP_CONFIG_DIR": str(config_dir)}):
                result = self.runner.invoke(app, ["mcp", str(source)])
            self.assertEqual(result.exit_code, 0, result.output)
            saved = json.loads((config_dir / "mcp.json").read_text(encoding="utf-8"))
            self.assertEqual(
                saved["mcpServers"]["sculta"]["args"],
                ["-y", "-p", "sculta-3d", "sculta-mcp"],
            )

    def test_mcp_list_imports_multiple_configs_from_servers_object(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "servers.json"
            source.write_text(
                json.dumps(
                    {
                        "servers": [
                            {"name": "filesystem", "command": "npx"},
                            {"name": "github", "command": "docker"},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            config_dir = root / "installed"

            with patch.dict(
                "os.environ",
                {"MINDCHAN_MCP_CONFIG_DIR": str(config_dir)},
            ):
                result = self.runner.invoke(app, ["mcp-list", str(source)])

            self.assertEqual(result.exit_code, 0, result.output)
            self.assertIn("Added 2 MCP server configs", result.output)
            self.assertEqual(
                [config.name for config in MCPManager(config_dir).load_configs()],
                ["filesystem", "github"],
            )

    def test_mcp_list_rejects_duplicate_names_without_installing_configs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "servers.json"
            source.write_text(
                json.dumps(
                    [
                        {"name": "filesystem", "command": "npx"},
                        {"name": "filesystem", "command": "docker"},
                    ]
                ),
                encoding="utf-8",
            )
            config_dir = root / "installed"

            with patch.dict(
                "os.environ",
                {"MINDCHAN_MCP_CONFIG_DIR": str(config_dir)},
            ):
                result = self.runner.invoke(app, ["mcp-list", str(source)])

            self.assertNotEqual(result.exit_code, 0)
            self.assertIn("duplicate server names", result.output)
            self.assertFalse(config_dir.exists())

    def test_reset_confirmation_cancel_preserves_database(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "dashboard.sqlite3"
            store = SQLiteStore(database)
            store.set_provider("https://example.test/v1", "model")
            store.close()

            with patch("mindchan.cli.DATABASE_PATH", database):
                result = self.runner.invoke(app, ["--reset"], input="n\n")

            self.assertEqual(result.exit_code, 0, result.output)
            self.assertIn("Reset cancelled", result.output)
            store = SQLiteStore(database)
            self.assertEqual(
                store.get_provider(),
                {"base_url": "https://example.test/v1", "model": "model"},
            )
            store.close()

    def test_confirmed_reset_recreates_empty_database_and_removes_sidecars(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "dashboard.sqlite3"
            store = SQLiteStore(database)
            store.set_provider("https://example.test/v1", "model")
            store.close()
            wal = database.with_name(database.name + "-wal")
            shm = database.with_name(database.name + "-shm")
            wal.write_text("stale wal", encoding="utf-8")
            shm.write_text("stale shm", encoding="utf-8")

            with patch("mindchan.cli.DATABASE_PATH", database):
                result = self.runner.invoke(app, ["--reset"], input="y\n")

            self.assertEqual(result.exit_code, 0, result.output)
            self.assertIn("Created a fresh Mindchan database", result.output)
            self.assertTrue(database.exists())
            self.assertFalse(wal.exists())
            self.assertFalse(shm.exists())
            store = SQLiteStore(database)
            self.assertIsNone(store.get_provider())
            self.assertFalse(store.has_profile())
            store.close()


if __name__ == "__main__":
    unittest.main()
