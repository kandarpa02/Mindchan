import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from mindchan import (
    InMemorySession,
    InMemoryStore,
    MindchanClient,
    SQLiteStore,
    StorageProvider,
    create_storage,
    create_tool,
)
from mindchan.tools.approval import (
    get_medium_risk_policy,
    get_tool_permission_mode,
    use_tool_approval_handler,
)
from mindchan.tools.memory import build_memory_tools
from pydantic import BaseModel


class EchoArgs(BaseModel):
    text: str


def _fake_workspace_service(_self, user_id: str = "local"):
    return SimpleNamespace(approvals=None, user_id=user_id)


def _client(**kwargs) -> MindchanClient:
    return MindchanClient(api_key="test-key", **kwargs)


class PublicSurfaceTests(unittest.TestCase):
    def test_public_imports(self):
        self.assertTrue(issubclass(InMemoryStore, StorageProvider))
        self.assertTrue(issubclass(SQLiteStore, StorageProvider))
        self.assertTrue(callable(create_tool))
        self.assertTrue(callable(create_storage))
        self.assertIsNotNone(InMemorySession)

    def test_tools_package_exports_every_tool(self):
        import mindchan.tools as tools

        for name in (
            "create_tool",
            "get_system_tools",
            "get_web_tools",
            "todo_write",
            "load_skill_tool",
            "build_memory_tools",
            "build_manage_database_tool",
            "build_request_approval_tool",
        ):
            self.assertIn(name, tools.__all__)
            self.assertTrue(hasattr(tools, name))

        self.assertEqual(
            {tool.name for tool in tools.get_web_tools()}, {"web", "browser"}
        )


class StorageFactoryTests(unittest.TestCase):
    def test_none_returns_in_memory_store(self):
        self.assertIsInstance(create_storage(), InMemoryStore)

    def test_path_returns_sqlite_store(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "sessions.sqlite3"
            store = create_storage(path)
            self.assertIsInstance(store, SQLiteStore)
            self.assertEqual(store.db_path, path.resolve())
            store.close()


class ClientConstructionTests(unittest.TestCase):
    def test_requires_api_key(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValueError):
                MindchanClient()

    def test_reads_environment_defaults(self):
        with patch.dict(
            os.environ,
            {
                "MINDCHAN_API_KEY": "env-key",
                "MINDCHAN_BASE_URL": "https://example.test/v1",
            },
            clear=True,
        ):
            client = MindchanClient()
        self.assertEqual(client.client.api_key, "env-key")
        self.assertEqual(str(client.client.base_url).rstrip("/"), "https://example.test/v1")

    def test_rejects_invalid_max_turns(self):
        with self.assertRaises(ValueError):
            _client(max_turns=0)


class AgentConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.client = _client()
        self.workspace_patch = patch.object(
            MindchanClient, "workspace_service", _fake_workspace_service
        )
        self.workspace_patch.start()
        self.addCleanup(self.workspace_patch.stop)
        close_patch = patch.object(
            self.client.client, "close", new_callable=AsyncMock
        )
        close_patch.start()
        self.addCleanup(close_patch.stop)

    def test_instructions_default_to_builtin_prompt(self):
        with patch(
            "mindchan.agents.workflow.load_agent_instructions",
            return_value="builtin",
        ):
            agent = self.client.create_agent("gpt-4o-mini")
            resolved = asyncio.run(agent.get_system_prompt(None))
        self.assertEqual(resolved, "builtin")

    def test_client_instructions_override_builtin(self):
        self.client.instructions = "client prompt"
        with patch(
            "mindchan.agents.workflow.load_agent_instructions",
            return_value="builtin",
        ) as loader:
            agent = self.client.create_agent("gpt-4o-mini")
        self.assertEqual(agent.instructions, "client prompt")
        loader.assert_not_called()

    def test_per_call_instructions_win(self):
        self.client.instructions = "client prompt"
        agent = self.client.create_agent(
            "gpt-4o-mini", instructions="per-call prompt"
        )
        self.assertEqual(agent.instructions, "per-call prompt")

    def test_extra_tools_are_appended(self):
        async def handler(args: EchoArgs):
            return args.text

        extra = create_tool("echo", "Echo text", EchoArgs, handler)
        self.client.extra_tools.append(extra)
        agent = self.client.create_agent("gpt-4o-mini")
        self.assertIn("echo", {tool.name for tool in agent.tools})

    def test_duplicate_extra_tool_is_rejected(self):
        async def handler(args: EchoArgs):
            return args.text

        extra = create_tool("web", "Duplicate web", EchoArgs, handler)
        self.client.extra_tools.append(extra)
        with self.assertRaises(ValueError):
            self.client.create_agent("gpt-4o-mini")

    def test_enabled_and_disabled_tools_filter_builtins(self):
        self.client.enabled_tools = {"read_file", "write_file", "web"}
        self.client.disabled_tools = {"web"}
        agent = self.client.create_agent("gpt-4o-mini")
        self.assertEqual(
            {tool.name for tool in agent.tools}, {"read_file", "write_file"}
        )

    def test_memory_tools_require_memory_api(self):
        self.assertEqual(build_memory_tools(InMemoryStore()), [])
        with tempfile.TemporaryDirectory() as temp_dir:
            store = SQLiteStore(Path(temp_dir) / "sessions.sqlite3")
            try:
                names = {tool.name for tool in build_memory_tools(store)}
            finally:
                store.close()
        self.assertEqual(names, {"save_memory", "search_memories", "delete_memory"})


class RunConfigurationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.client = _client(
            permission_mode="manual",
            medium_risk="auto",
            approval_handler=AsyncMock(return_value=True),
            max_turns=7,
        )
        workspace_patch = patch.object(
            MindchanClient, "workspace_service", _fake_workspace_service
        )
        workspace_patch.start()
        self.addCleanup(workspace_patch.stop)

    async def test_chat_box_applies_approval_context_and_max_turns(self):
        captured = {}

        def fake_run_streamed(**kwargs):
            captured.update(kwargs)
            captured["permission_mode"] = get_tool_permission_mode()
            captured["medium_risk"] = get_medium_risk_policy()
            return SimpleNamespace()

        with patch(
            "mindchan.agents.workflow.Runner.run_streamed", fake_run_streamed
        ):
            result = await self.client.chat_box("gpt-4o-mini", "hello")

        self.assertIsNotNone(result)
        self.assertEqual(captured["permission_mode"], "manual")
        self.assertEqual(captured["medium_risk"], "auto")
        self.assertEqual(captured["max_turns"], 7)
        # The context is scoped to the run, not leaked to the caller.
        self.assertEqual(get_tool_permission_mode(), "auto")
        self.assertEqual(get_medium_risk_policy(), "manual")

    async def test_outer_approval_scope_wins_over_client_defaults(self):
        from mindchan.tools.approval import (
            use_medium_risk_policy,
            use_tool_permission_mode,
        )

        captured = {}

        def fake_run_streamed(**kwargs):
            captured["permission_mode"] = get_tool_permission_mode()
            captured["medium_risk"] = get_medium_risk_policy()
            return SimpleNamespace()

        client = _client(permission_mode="auto", medium_risk="auto")
        with use_tool_permission_mode("manual"), use_medium_risk_policy("manual"):
            with patch(
                "mindchan.agents.workflow.Runner.run_streamed", fake_run_streamed
            ):
                await client.chat_box("gpt-4o-mini", "hello")

        self.assertEqual(captured["permission_mode"], "manual")
        self.assertEqual(captured["medium_risk"], "manual")

    async def test_chat_box_per_call_max_turns_overrides_default(self):
        captured = {}

        def fake_run_streamed(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace()

        with patch(
            "mindchan.agents.workflow.Runner.run_streamed", fake_run_streamed
        ):
            await self.client.chat_box("gpt-4o-mini", "hello", max_turns=3)

        self.assertEqual(captured["max_turns"], 3)

    async def test_aclose_releases_resources(self):
        memory = SimpleNamespace(close=AsyncMock())
        client = _client(memory=memory)
        client.mcp_manager = SimpleNamespace(stop_all=AsyncMock())
        client.client.close = AsyncMock()

        await client.aclose()

        client.mcp_manager.stop_all.assert_awaited_once()
        memory.close.assert_awaited_once()
        client.client.close.assert_awaited_once()

    async def test_async_context_manager_closes(self):
        client = _client()
        client.client.close = AsyncMock()
        async with client as entered:
            self.assertIs(entered, client)
        client.client.close.assert_awaited_once()


class ToolCreationTests(unittest.IsolatedAsyncioTestCase):
    async def test_create_tool_passes_risk_and_target_to_approval(self):
        async def handler(args: EchoArgs):
            return {"echo": args.text}

        tool = create_tool(
            "remember",
            "Remember text",
            EchoArgs,
            handler,
            requires_approval=True,
            risk="high",
            target="memory://notes",
        )

        calls = []

        async def approve(request):
            calls.append(request)
            return True

        from mindchan.tools.approval import use_tool_permission_mode

        with use_tool_permission_mode("manual"), use_tool_approval_handler(approve):
            output = await tool.on_invoke_tool(SimpleNamespace(), '{"text":"hi"}')

        self.assertEqual(calls[0].operation, "remember")
        self.assertEqual(calls[0].risk, "high")
        self.assertEqual(calls[0].target, "memory://notes")
        self.assertIn("hi", output)
