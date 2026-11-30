import json
import logging
import tempfile
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from typing import Any

from agents import FunctionTool, OpenAIChatCompletionsModel
from agents.tool_context import ToolContext
from mcp.types import CallToolResult, Tool

from parentheys.agents.workflow import ParentheysClient
from parentheys.mcp import MCPManager, MCPServerConfig, MCPServerConnection
from parentheys.tools.approval import (
    use_tool_approval_handler,
    use_tool_permission_mode,
)


class MCPConfigTests(unittest.TestCase):
    def test_from_file_defaults_name_and_resolves_environment_references(self):
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "filesystem.json"
            config_path.write_text(
                json.dumps(
                    {
                        "command": "node",
                        "args": ["server.js"],
                        "env": {"TOKEN": "${PARENTHEYS_TEST_MCP_TOKEN}"},
                    }
                ),
                encoding="utf-8",
            )
            with patch.dict("os.environ", {"PARENTHEYS_TEST_MCP_TOKEN": "secret-value"}):
                config = MCPServerConfig.from_file(config_path)
                params = config.to_stdio_params()

        self.assertEqual(config.name, "filesystem")
        self.assertEqual(params.env, {"TOKEN": "secret-value"})

    def test_missing_environment_reference_fails_explicitly(self):
        config = MCPServerConfig(
            name="test",
            command="node",
            env={"TOKEN": "${PARENTHEYS_MISSING_MCP_TOKEN}"},
        )

        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(ValueError, "PARENTHEYS_MISSING_MCP_TOKEN"):
                config.to_stdio_params()

    def test_config_rejects_nonpositive_tool_timeout(self):
        with self.assertRaises(ValueError):
            MCPServerConfig(name="test", command="node", timeout=0)


class MCPToolBridgeTests(unittest.IsolatedAsyncioTestCase):
    def _tool(self, annotations=None):
        values = {
            "name": "search files",
            "description": "Search files",
            "inputSchema": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
            },
        }
        if annotations is not None:
            values["annotations"] = {"readOnlyHint": True}
        return Tool.model_validate(values)

    def _context(self, name: str) -> ToolContext[Any]:
        return ToolContext[Any](
            context={},
            tool_name=name,
            tool_call_id="test-call",
            tool_arguments='{"query":"notes"}',
        )

    async def test_read_only_annotation_does_not_skip_approval(self):
        connection = MCPServerConnection(
            MCPServerConfig(name="files", command="node")
        )
        connection.session = SimpleNamespace(
            call_tool=AsyncMock(
                return_value=CallToolResult.model_validate(
                    {
                        "content": [{"type": "text", "text": "found"}],
                    }
                )
            )
        )
        tool = connection._wrap_tool(self._tool(annotations=True))

        async def approve(*_args):
            return True

        with (
            use_tool_permission_mode("manual"),
            use_tool_approval_handler(approve),
        ):
            result = await tool.on_invoke_tool(
                self._context(tool.name),
                '{"query":"notes"}',
            )

        self.assertEqual(result, "found")
        connection.session.call_tool.assert_awaited_once_with(
            "search files",
            {"query": "notes"},
        )
        self.assertTrue(tool.name.startswith("mcp_files_search_files_"))
        self.assertLessEqual(len(tool.name), 64)

    async def test_unannotated_tool_requires_approval_and_denial_blocks_call(self):
        connection = MCPServerConnection(
            MCPServerConfig(name="files", command="node")
        )
        connection.session = SimpleNamespace(call_tool=AsyncMock())
        tool = connection._wrap_tool(self._tool())

        async def deny(*_args):
            return False

        with (
            use_tool_permission_mode("manual"),
            use_tool_approval_handler(deny),
        ):
            result = await tool.on_invoke_tool(
                self._context(tool.name),
                '{"query":"notes"}',
            )

        self.assertIn("denied", result.lower())
        connection.session.call_tool.assert_not_awaited()

    async def test_tool_error_is_not_returned_as_success(self):
        connection = MCPServerConnection(
            MCPServerConfig(name="files", command="node")
        )
        connection.session = SimpleNamespace(
            call_tool=AsyncMock(
                return_value=CallToolResult.model_validate(
                    {
                        "content": [
                            {"type": "text", "text": "permission denied"}
                        ],
                        "isError": True,
                    }
                )
            )
        )
        tool = connection._wrap_tool(self._tool(annotations=True))

        async def approve(*_args):
            return True

        with (
            use_tool_permission_mode("manual"),
            use_tool_approval_handler(approve),
        ):
            with self.assertRaisesRegex(RuntimeError, "permission denied"):
                await tool.on_invoke_tool(
                    self._context(tool.name),
                    '{"query":"notes"}',
                )


class MCPConnectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_connection_contexts_are_closed_on_shutdown(self):
        transport_closed = False

        @asynccontextmanager
        async def fake_stdio(_params):
            nonlocal transport_closed
            try:
                yield ("read-stream", "write-stream")
            finally:
                transport_closed = True

        class FakeSession:
            closed = False

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                self.closed = True

            async def initialize(self):
                return None

            async def list_tools(self):
                return SimpleNamespace(tools=[])

        session = FakeSession()
        connection = MCPServerConnection(
            MCPServerConfig(name="test", command="node")
        )
        with (
            patch("parentheys.mcp.bridge.stdio_client", side_effect=fake_stdio),
            patch("parentheys.mcp.bridge.ClientSession", return_value=session),
        ):
            await connection.connect()
            self.assertIs(connection.session, session)
            await connection.close()

        self.assertTrue(session.closed)
        self.assertTrue(transport_closed)
        self.assertIsNone(connection.session)


class MCPManagerTests(unittest.IsolatedAsyncioTestCase):
    def test_load_configs_skips_disabled_and_bad_configs(self):
        with tempfile.TemporaryDirectory() as directory:
            config_dir = Path(directory)
            (config_dir / "enabled.json").write_text(
                '{"command":"node","enabled":true}',
                encoding="utf-8",
            )
            (config_dir / "disabled.json").write_text(
                '{"command":"node","enabled":false}',
                encoding="utf-8",
            )
            (config_dir / "broken.json").write_text("{", encoding="utf-8")

            with self.assertLogs("parentheys.mcp.manager", level=logging.ERROR):
                configs = MCPManager(config_dir).load_configs()

        self.assertEqual([config.name for config in configs], ["enabled"])

    async def test_start_all_continues_when_one_server_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            config_dir = Path(directory)
            for name in ("broken", "working"):
                (config_dir / f"{name}.json").write_text(
                    '{"command":"node"}',
                    encoding="utf-8",
                )

            class FakeConnection:
                def __init__(self, config):
                    self.config = config
                    self.tools = []
                    self.closed = False

                async def connect(self):
                    if self.config.name == "broken":
                        raise RuntimeError("server failed")
                    self.tools = [self.config.name]
                    return self.tools

                async def close(self):
                    self.closed = True

            manager = MCPManager(config_dir)
            with (
                patch("parentheys.mcp.manager.MCPServerConnection", FakeConnection),
                self.assertLogs("parentheys.mcp.manager", level=logging.ERROR),
            ):
                tools = await manager.start_all()

            self.assertEqual(tools, ["working"])
            self.assertEqual(
                manager.get_tools_for_server("working"),
                ["working"],
            )
            self.assertEqual(manager.get_tools_for_server("broken"), [])
            await manager.stop_all()

    async def test_dashboard_lifespan_starts_and_stops_mcp_manager(self):
        from parentheys.dashboard import create_app

        manager = AsyncMock()
        manager.start_all.return_value = []
        with tempfile.TemporaryDirectory() as directory:
            with patch("parentheys.dashboard.MCPManager", return_value=manager):
                app = create_app(database_path=Path(directory) / "dashboard.sqlite3")
                async with app.router.lifespan_context(app):
                    manager.start_all.assert_awaited_once()
                    manager.stop_all.assert_not_awaited()

        manager.stop_all.assert_awaited_once()

    def test_parentheys_includes_connected_mcp_tools(self):
        async def invoke(_context, _arguments):
            return "connected"

        mcp_tool = FunctionTool(
            name="mcp_test_tool",
            description="Test MCP tool",
            params_json_schema={"type": "object", "properties": {}},
            on_invoke_tool=invoke,
            strict_json_schema=False,
        )
        manager = SimpleNamespace(get_tools=lambda: [mcp_tool])
        client = ParentheysClient(
            base_url="https://example.test/v1",
            api_key="test-key",
            mcp_manager=manager,
        )
        model = OpenAIChatCompletionsModel(
            model="test-model",
            openai_client=client.client,
        )

        agent = client.create_agent(model)

        self.assertIn(mcp_tool, agent.tools)


if __name__ == "__main__":
    unittest.main()
