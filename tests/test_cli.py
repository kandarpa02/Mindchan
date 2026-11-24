import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from orbit_agent.agents.storage import SQLiteStore
from orbit_agent.cli import app
from orbit_agent.mcp import MCPManager


class CliTests(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()

    def test_help_lists_reset_and_dashboard_commands(self):
        result = self.runner.invoke(app, ["--help"])

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("--reset", result.output)
        self.assertIn("dashboard", result.output)
        self.assertIn("mcp", result.output)
        self.assertIn("mcp-list", result.output)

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
                {"ORBIT_MCP_CONFIG_DIR": str(config_dir)},
            ):
                result = self.runner.invoke(app, ["mcp", str(source)])

            self.assertEqual(result.exit_code, 0, result.output)
            self.assertIn("Added MCP server 'filesystem'", result.output)
            self.assertEqual(
                [config.name for config in MCPManager(config_dir).load_configs()],
                ["filesystem"],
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
                {"ORBIT_MCP_CONFIG_DIR": str(config_dir)},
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
                {"ORBIT_MCP_CONFIG_DIR": str(config_dir)},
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

            with patch("orbit_agent.cli.DATABASE_PATH", database):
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

            with patch("orbit_agent.cli.DATABASE_PATH", database):
                result = self.runner.invoke(app, ["--reset"], input="y\n")

            self.assertEqual(result.exit_code, 0, result.output)
            self.assertIn("Created a fresh Orbit database", result.output)
            self.assertTrue(database.exists())
            self.assertFalse(wal.exists())
            self.assertFalse(shm.exists())
            store = SQLiteStore(database)
            self.assertIsNone(store.get_provider())
            self.assertFalse(store.has_profile())
            store.close()


if __name__ == "__main__":
    unittest.main()
