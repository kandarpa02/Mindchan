import asyncio
import tempfile
import unittest
import base64
import json
import re
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from openai.types.responses import ResponseCompletedEvent
from openai.types.model import Model

from mindchan.dashboard import (
    ChatRequest,
    ToolApprovalDecision,
    _agent_input,
    create_app,
    render_markdown,
)
from mindchan.agents.storage import SQLiteStore
from mindchan.agents.workflow import MindchanClient
from mindchan.prompts.base import load_agent_instructions
from skills.base import list_skills, load_skill
from mindchan.tools.approval import request_tool_approval
from openai.types.responses import ResponseTextDeltaEvent


class FakeRun:
    final_output = "Hello from Mindchan"

    def __init__(self, store, session_id, user_id, message, events=None):
        self.store = store
        self.session_id = session_id
        self.user_id = user_id
        self.message = message
        self.events = events or []

    async def stream_events(self):
        session = self.store.get_session(self.session_id, self.user_id)
        await session.add_items(
            [
                {"role": "user", "content": self.message},
                {"role": "assistant", "content": self.final_output},
            ]
        )
        for event in self.events:
            yield event
        if False:
            yield None


class FakeClient:
    def __init__(self, store, events=None):
        self.store = store
        self.last_input = None
        self.events = events or []

    async def chat_box(self, *args, **kwargs):
        self.last_input = args[1]
        return FakeRun(
            self.store,
            kwargs["session_id"],
            kwargs["user_id"],
            self.last_input,
            self.events,
        )

    async def list_models(self):
        return [
            {"id": "test-model", "context_window": 65536},
            {"id": "unknown-model", "context_window": None},
        ]


class CancellableRun:
    final_output = ""

    def __init__(self):
        self.cancelled = False
        self.allow_finish = asyncio.Event()

    async def stream_events(self):
        yield SimpleNamespace(
            type="raw_response_event",
            data=ResponseTextDeltaEvent.model_construct(
                delta="Partial answer",
                sequence_number=1,
                type="response.output_text.delta",
                item_id="item-1",
                output_index=0,
                content_index=0,
            ),
        )
        await self.allow_finish.wait()
        yield SimpleNamespace(
            type="raw_response_event",
            data=ResponseTextDeltaEvent.model_construct(
                delta=" complete",
                sequence_number=2,
                type="response.output_text.delta",
                item_id="item-1",
                output_index=0,
                content_index=0,
            ),
        )

    def cancel(self):
        self.cancelled = True
        self.allow_finish.set()


class FakeCredentials:
    def __init__(self):
        self.secrets = {}

    def get_password(self, service, username):
        return self.secrets.get((service, username))

    def set_password(self, service, username, password):
        self.secrets[(service, username)] = password


def create_test_profile(client):
    response = client.post(
        "/api/auth/create",
        json={
            "display_name": "Test User",
            "github_account": "test-user",
            "pronouns": "they/them",
            "hobbies": "reading and hiking",
            "objective": "Learn new subjects and skills",
            "custom_objective": "",
            "password": "test-profile-password",
        },
    )
    if response.status_code != 200:
        raise AssertionError(f"Could not create test profile: {response.text}")


class SQLiteStoreTests(unittest.IsolatedAsyncioTestCase):
    def test_local_mode_rejects_lan_host_headers(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(Path(directory) / "dashboard.sqlite3")
            with TestClient(app, base_url="http://127.0.0.1") as client:
                self.assertEqual(client.get("/api/status").status_code, 200)
                self.assertEqual(
                    client.get("/api/status", headers={"Host": "192.168.1.20:3940"}).status_code,
                    400,
                )

    def test_lan_mode_accepts_machine_ip_host_header(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(
                Path(directory) / "dashboard.sqlite3",
                allow_remote=True,
            )
            with TestClient(app, base_url="http://192.168.1.20:3940") as client:
                self.assertEqual(client.get("/api/status").status_code, 200)

    def test_lan_dashboard_does_not_require_secure_context_apis(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(Path(directory) / "dashboard.sqlite3", allow_remote=True)
            with TestClient(app, base_url="http://192.168.1.20:3940") as client:
                index = client.get("/")
                html = index.text
                script = client.get("/static/app.js").text
                self.assertEqual(index.headers["Cache-Control"], "no-store")
                self.assertIn('src="/static/app.js?v=5"', html)
                self.assertIn("function createSessionId()", script)
                self.assertEqual(script.count("sessionId: createSessionId()"), 1)
                self.assertEqual(script.count("state.sessionId = createSessionId()"), 1)
                self.assertNotIn("sessionId: crypto.randomUUID()", script)
                self.assertNotIn("state.sessionId = crypto.randomUUID()", script)
                self.assertIn("crypto.getRandomValues", script)
                self.assertIn("async function copyText(text)", script)
                self.assertIn("document.execCommand", script)

    async def test_skill_catalog_api_lists_existing_skills(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(
                Path(directory) / "dashboard.sqlite3",
                credentials=FakeCredentials(),
            )
            endpoint = next(
                route.endpoint
                for route in app.routes
                if getattr(route, "path", None) == "/api/skills"
            )
            response = await endpoint()

        self.assertEqual(response, {"skills": list_skills()})

    def test_selected_skill_instructions_are_added_to_agent_input(self):
        programming_instructions = load_skill("programming")
        search_instructions = load_skill("web_search")

        self.assertEqual(_agent_input("Build a tool.", []), "Build a tool.")
        agent_input = _agent_input(
            "Build a tool.",
            [],
            [
                ("programming", programming_instructions),
                ("web_search", search_instructions),
            ],
        )

        self.assertIn("skills explicitly selected", agent_input)
        self.assertIn("<selected_skills>", agent_input)
        self.assertIn(programming_instructions, agent_input)
        self.assertIn(search_instructions, agent_input)
        self.assertTrue(agent_input.endswith("User request:\nBuild a tool."))

    async def test_invalid_or_duplicate_selected_skills_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(
                Path(directory) / "dashboard.sqlite3",
                credentials=FakeCredentials(),
            )
            app.state.client = object()
            endpoint = next(
                route.endpoint
                for route in app.routes
                if getattr(route, "path", None) == "/api/chat"
            )
            for selected_skills in (
                ["not-a-skill"],
                ["programming", "programming"],
            ):
                with self.assertRaises(HTTPException) as exception:
                    await endpoint(
                        ChatRequest(
                            session_id="test-chat",
                            message="Build a tool.",
                            model="test-model",
                            selected_skills=selected_skills,
                        )
                    )
                self.assertEqual(exception.exception.status_code, 422)

    async def test_context_usage_breaks_down_instructions_skills_prompt_and_history(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SQLiteStore(Path(directory) / "dashboard.sqlite3")
            session = store.get_session("context-chat", "dashboard")
            prior_items = [
                {"role": "user", "content": "Earlier question"},
                {"role": "assistant", "content": "Earlier answer"},
            ]
            prompt = {"role": "user", "content": "Current question"}
            skill_instructions = "Loaded skill instructions"
            await session.add_items(
                [
                    *prior_items,
                    prompt,
                    {
                        "type": "function_call",
                        "name": "load_skill",
                        "call_id": "skill-1",
                        "arguments": '{"name":"web_search"}',
                    },
                    {
                        "type": "function_call_output",
                        "call_id": "skill-1",
                        "output": json.dumps(
                            {
                                "name": "web_search",
                                "instructions": skill_instructions,
                            }
                        ),
                    },
                    {"role": "assistant", "content": "Current answer"},
                ]
            )

            usage = await store.context_usage("context-chat")
            categories = usage["categories"]

            self.assertEqual(
                categories["agent_instructions"],
                (len(load_agent_instructions(include_memory_instructions=True)) + 3) // 4,
            )
            self.assertEqual(categories["skills"], (len(skill_instructions) + 3) // 4)
            self.assertEqual(categories["prompt"], (len(str(prompt)) + 3) // 4)
            self.assertEqual(
                categories["history"],
                (sum(len(str(item)) for item in prior_items) + 3) // 4,
            )
            self.assertEqual(usage["tokens"], sum(categories.values()))
            store.close()

    async def test_model_listing_reads_optional_context_window_metadata(self):
        models = [
            Model(
                id="known-model",
                created=0,
                object="model",
                owned_by="provider",
                context_window=32768,
            ),
            Model(
                id="unknown-model",
                created=0,
                object="model",
                owned_by="provider",
            ),
        ]
        client = object.__new__(MindchanClient)
        client.client = SimpleNamespace(
            models=SimpleNamespace(
                list=AsyncMock(return_value=SimpleNamespace(data=models))
            )
        )

        self.assertEqual(
            await client.list_models(),
            [
                {"id": "known-model", "context_window": 32768},
                {"id": "unknown-model", "context_window": None},
            ],
        )

    def test_markdown_supports_common_syntax_and_removes_unsafe_markup(self):
        rendered = render_markdown(
            "# A title\n\n**Bold** and `inline`.\n\n"
            "```python\nprint('hi')\n```\n\n"
            "| A | B |\n| --- | --- |\n| one | two |\n\n"
            "[unsafe](javascript:alert(1))\n\n"
            "<script>alert(1)</script>"
        )

        self.assertIn("<h1>A title</h1>", rendered)
        self.assertIn("<strong>Bold</strong>", rendered)
        self.assertIn('<code class="language-python">', rendered)
        self.assertIn("<table>", rendered)
        self.assertNotIn("<script", rendered.lower())
        self.assertNotIn('href="javascript:', rendered.lower())

    async def test_session_and_chat_messages_survive_store_recreation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mindchan.sqlite3"
            store = SQLiteStore(path)
            session = store.get_session("chat-1", "dashboard")
            await session.add_items([{"role": "user", "content": "hello"}])
            store.touch_chat("chat-1", "A saved chat")
            store.save_message("chat-1", "user", "hello")
            store.close()

            reopened = SQLiteStore(path)
            restored_session = reopened.get_session("chat-1", "dashboard")
            self.assertEqual(await restored_session.get_items(), [{"role": "user", "content": "hello"}])
            self.assertEqual(reopened.list_messages("chat-1")[0]["content"], "hello")
            self.assertEqual(reopened.list_chats()[0]["title"], "A saved chat")
            reopened.close()

    async def test_assistant_token_usage_is_saved_and_legacy_schema_is_migrated(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dashboard.sqlite3"
            connection = sqlite3.connect(path)
            try:
                connection.execute(
                    """
                    CREATE TABLE dashboard_messages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        session_id TEXT NOT NULL,
                        role TEXT NOT NULL,
                        content TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                    """
                )
            finally:
                connection.close()
            store = SQLiteStore(path)
            store.save_message(
                "usage-chat",
                "assistant",
                "Answer",
                usage={"input_tokens": 12, "output_tokens": 8},
            )
            self.assertEqual(
                store.list_messages("usage-chat"),
                [
                    {
                        "role": "assistant",
                        "content": "Answer",
                        "attachments": [],
                        "usage": {"input_tokens": 12, "output_tokens": 8},
                    }
                ],
            )
            store.close()

    async def test_editing_a_turn_truncates_later_session_and_transcript_items(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SQLiteStore(Path(directory) / "mindchan.sqlite3")
            session = store.get_session("chat-1", "dashboard")
            await session.add_items(
                [
                    {"role": "user", "content": "first"},
                    {"role": "assistant", "content": "first answer"},
                    {"role": "user", "content": "second"},
                    {"role": "assistant", "content": "second answer"},
                ]
            )
            store.save_message("chat-1", "user", "first")
            store.save_message("chat-1", "assistant", "first answer")
            store.save_message(
                "chat-1",
                "user",
                "second",
                attachments=[
                    {
                        "file_name": "note.txt",
                        "mime_type": "text/plain",
                        "content": b"kept file",
                    }
                ],
            )
            store.save_message("chat-1", "assistant", "second answer")

            retained = await store.replace_user_message(
                "chat-1",
                2,
                "edited second",
                user_id="dashboard",
            )

            self.assertEqual(
                await session.get_items(),
                [
                    {"role": "user", "content": "first"},
                    {"role": "assistant", "content": "first answer"},
                ],
            )
            self.assertEqual(retained[0]["content"], b"kept file")
            self.assertEqual(
                [item["content"] for item in store.list_messages("chat-1")],
                ["first", "first answer", "edited second"],
            )
            store.close()

    def test_memory_search_is_scoped_and_deduplicated(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SQLiteStore(Path(directory) / "mindchan.sqlite3")
            first = store.add_memory("dashboard", "My favorite color is green.")
            duplicate = store.add_memory("dashboard", "My favorite color is green.")
            store.add_memory("other-user", "My favorite color is blue.")

            self.assertEqual(first["id"], duplicate["id"])
            self.assertEqual(
                [item["content"] for item in store.search_memories("favorite color", "dashboard")],
                ["My favorite color is green."],
            )
            self.assertTrue(store.delete_memory(first["id"], "dashboard"))
            self.assertFalse(store.delete_memory(first["id"], "dashboard"))
            store.close()

    async def test_profile_instructions_are_bounded_and_profile_memory_is_synced(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SQLiteStore(Path(directory) / "mindchan.sqlite3")
            profile = {
                "display_name": "Mindchan User",
                "github_account": "@mindchan-user",
                "pronouns": "they/them",
                "hobbies": "reading " * 100,
                "objective": "custom",
                "custom_objective": "Build useful tools " * 100,
            }
            store.create_profile(profile, "salt", "hash")

            instructions = store.get_profile_instructions()
            memories = store.search_memories("Mindchan User", "dashboard", limit=10)
            self.assertLessEqual(len(instructions.encode("utf-8")), 1000)
            self.assertIn("Mindchan User", instructions)
            self.assertIn("Build useful tools", instructions)
            self.assertTrue(any("GitHub account: @mindchan-user" in item["content"] for item in memories))
            self.assertTrue(any("Main objective: Build useful tools" in item["content"] for item in memories))
            context = await store.context_usage("profile-chat")
            self.assertEqual(
                context["categories"]["agent_instructions"],
                (
                    len(
                        load_agent_instructions(
                            include_memory_instructions=True,
                            profile_instructions=instructions,
                        )
                    )
                    + 3
                )
                // 4,
            )

            manual_memory = store.add_memory("dashboard", "Please keep this memory.")
            store.update_profile(
                {
                    **profile,
                    "display_name": "New Name",
                    "custom_objective": "Learn design",
                }
            )
            updated_memories = store.search_memories("", "dashboard", limit=10)
            self.assertFalse(any("Mindchan User" in item["content"] for item in updated_memories))
            self.assertTrue(any("New Name" in item["content"] for item in updated_memories))
            self.assertTrue(any(item["id"] == manual_memory["id"] for item in updated_memories))
            store.close()

    def test_profile_authentication_gates_dashboard_apis(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(Path(directory) / "dashboard.sqlite3")
            with TestClient(app, base_url="http://127.0.0.1") as client:
                status = client.get("/api/status").json()
                self.assertFalse(status["profile_exists"])
                self.assertFalse(status["authenticated"])
                self.assertEqual(client.get("/api/chats").status_code, 401)

                created = client.post(
                    "/api/auth/create",
                    json={
                        "display_name": "Profile Owner",
                        "github_account": "owner",
                        "pronouns": "she/her",
                        "hobbies": "gardening",
                        "objective": "Plan my day and manage tasks",
                        "password": "unique-local-password",
                    },
                )
                self.assertEqual(created.status_code, 200)
                self.assertNotIn("unique-local-password", created.text)
                self.assertTrue(created.cookies.get("mindchan_dashboard_session"))
                self.assertEqual(
                    created.cookies.get("mindchan_dashboard_session"),
                    client.cookies.get("mindchan_dashboard_session"),
                )
                self.assertEqual(client.get("/api/profile").json()["profile"]["display_name"], "Profile Owner")
                self.assertEqual(client.get("/api/chats").status_code, 200)
                self.assertEqual(
                    client.post(
                        "/api/auth/create",
                        json={
                            "display_name": "Another",
                            "password": "another-local-password",
                            "objective": "custom",
                            "custom_objective": "Learn",
                        },
                    ).status_code,
                    409,
                )

                client.post("/api/auth/logout")
                self.assertEqual(client.get("/api/memories").status_code, 401)
                self.assertEqual(
                    client.post("/api/auth/login", json={"password": "wrong-password"}).status_code,
                    401,
                )
                login = client.post(
                    "/api/auth/login",
                    json={"password": "unique-local-password"},
                )
                self.assertEqual(login.status_code, 200)
                self.assertTrue(client.get("/api/status").json()["authenticated"])
                self.assertNotIn(
                    "unique-local-password",
                    Path(directory, "dashboard.sqlite3").read_bytes().decode(
                        "latin-1"
                    ),
                )

    def test_chat_endpoint_streams_and_persists_both_messages(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(Path(directory) / "dashboard.sqlite3")
            with TestClient(app, base_url="http://127.0.0.1") as client:
                create_test_profile(client)
                fake_client = FakeClient(
                    app.state.store,
                    events=[
                        SimpleNamespace(
                            type="raw_response_event",
                            data=ResponseCompletedEvent.model_construct(
                                response=SimpleNamespace(
                                    usage=SimpleNamespace(
                                        input_tokens=17,
                                        output_tokens=6,
                                    )
                                ),
                                sequence_number=1,
                                type="response.completed",
                            ),
                        ),
                        SimpleNamespace(
                            type="run_item_stream_event",
                            item=SimpleNamespace(
                                type="tool_call_item",
                                raw_item=SimpleNamespace(
                                    name="web",
                                    arguments='{"action":"search"}',
                                ),
                                call_id="search-1",
                            ),
                        ),
                        SimpleNamespace(
                            type="run_item_stream_event",
                            item=SimpleNamespace(
                                type="tool_call_output_item",
                                call_id="search-1",
                                output="Found three useful pages",
                            ),
                        ),
                    ],
                )
                app.state.client = fake_client
                app.state.default_model = "test-model"
                model_response = client.get("/api/models")
                self.assertEqual(
                    model_response.json(),
                    {
                        "models": ["test-model", "unknown-model"],
                        "context_windows": {
                            "test-model": 65536,
                            "unknown-model": None,
                        },
                    },
                )
                response = client.post(
                    "/api/chat",
                    json={
                        "session_id": "test-chat",
                        "message": "Hello",
                        "model": "test-model",
                    },
                )

                self.assertEqual(response.status_code, 200)
                self.assertIn('"type": "delta"', response.text)
                self.assertIn('"type": "markdown"', response.text)
                self.assertIn("Hello from Mindchan", response.text)
                self.assertIn("Running web", response.text)
                self.assertIn("Web complete", response.text)
                self.assertIn("Found three useful pages", response.text)
                self.assertIn('"type": "done"', response.text)
                self.assertIn('"context_window": 65536', response.text)
                self.assertIn('"agent_instructions":', response.text)
                self.assertIn(
                    '"usage": {"input_tokens": 17, "output_tokens": 6}',
                    response.text,
                )
                self.assertEqual(
                    client.get("/api/chats/test-chat/messages").json()["messages"],
                    [
                        {
                            "role": "user",
                            "content": "Hello",
                            "attachments": [],
                            "html": "<p>Hello</p>",
                        },
                        {
                            "role": "assistant",
                            "content": "Hello from Mindchan",
                            "attachments": [],
                            "html": "<p>Hello from Mindchan</p>",
                            "usage": {"input_tokens": 17, "output_tokens": 6},
                        },
                    ],
                )
                self.assertEqual(fake_client.last_input, "Hello")
                self.assertIn("/static/app.css", client.get("/").text)
                dashboard_html = client.get("/").text
                self.assertIn("<title>Mindchan</title>", dashboard_html)
                self.assertIn('class="app" id="app"', dashboard_html)
                self.assertIn('id="contextBar"', dashboard_html)
                self.assertIn('id="contextLegend"', dashboard_html)
                self.assertIn('id="welcomeTitle"', dashboard_html)
                self.assertIn('id="themeToggle"', dashboard_html)
                self.assertIn('<h2>Workflow</h2>', dashboard_html)
                for redundant_copy in (
                    ">LOCAL</span>",
                    "LIVE TRACE",
                    "Private on this device",
                    "YOUR LOCAL AI WORKSPACE",
                    "Agent workflow",
                    '<button class="suggestion">',
                ):
                    self.assertNotIn(redundant_copy, dashboard_html)
                app_script = client.get("/static/app.js")
                self.assertEqual(app_script.status_code, 200)
                self.assertIn("function applyTheme(theme)", app_script.text)
                self.assertIn('localStorage.setItem("mindchan-theme", theme)', app_script.text)
                self.assertIn("WELCOME_HEADLINES", app_script.text)
                self.assertIn("A little more Mindchan.", app_script.text)
                self.assertIn("suggestionsForMessages", app_script.text)
                headline_list = re.search(
                    r"const WELCOME_HEADLINES = \[(.*?)\n  \];",
                    app_script.text,
                    re.DOTALL,
                )
                self.assertIsNotNone(headline_list)
                self.assertEqual(
                    len(re.findall(r'^\s+"', headline_list.group(1), re.MULTILINE)),
                    50,
                )
                app_css = client.get("/static/app.css")
                self.assertEqual(app_css.status_code, 200)
                self.assertIn(':root[data-theme="light"]', app_css.text)
                self.assertIn('font-family: "Newsreader", Georgia, serif;', app_css.text)
                self.assertIn('rel="icon"', dashboard_html)
                self.assertNotIn("mindchan-mark", dashboard_html)
                self.assertIn(
                    '<a class="brand" href="/" aria-label="Mindchan home"><span>Mindchan</span></a>',
                    dashboard_html,
                )
                favicon = client.get("/static/favicon.png")
                self.assertEqual(favicon.status_code, 200)
                preview = client.post(
                    "/api/markdown",
                    json={"content": "A **formatted** message"},
                )
                self.assertEqual(
                    preview.json()["html"],
                    "<p>A <strong>formatted</strong> message</p>",
                )
                self.assertEqual(client.delete("/api/chats/test-chat").status_code, 200)
                self.assertEqual(client.get("/api/chats").json()["chats"], [])

    def test_file_actions_are_limited_to_existing_workspace_files(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory) / "workspace"
            workspace.mkdir()
            target = workspace / "python_tasks" / "report.pdf"
            target.parent.mkdir()
            target.write_bytes(b"pdf")
            outside = Path(directory) / "outside.pdf"
            outside.write_bytes(b"pdf")
            app = create_app(workspace / "dashboard.sqlite3")
            with (
                patch("mindchan.tools.system.WORKSPACE", workspace),
                patch("mindchan.dashboard._perform_file_action") as perform,
                TestClient(app, base_url="http://127.0.0.1") as client,
            ):
                create_test_profile(client)
                opened = client.post(
                    "/api/files/action",
                    json={"path": "python_tasks/report.pdf", "action": "open"},
                )
                self.assertEqual(opened.status_code, 200)
                perform.assert_called_once_with(target.resolve(), "open")
                denied = client.post(
                    "/api/files/action",
                    json={"path": str(outside), "action": "open"},
                )
                self.assertEqual(denied.status_code, 403)
                missing = client.post(
                    "/api/files/action",
                    json={"path": "python_tasks/missing.pdf", "action": "reveal"},
                )
                self.assertEqual(missing.status_code, 404)

    async def test_closing_stream_keeps_background_run_alive(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(Path(directory) / "dashboard.sqlite3")
            run = CancellableRun()

            class CancellableClient:
                async def chat_box(self, *args, **kwargs):
                    return run

            app.state.client = CancellableClient()
            chat_route = next(
                route for route in app.routes
                if getattr(route, "path", None) == "/api/chat"
            )
            response = await chat_route.endpoint(
                ChatRequest(
                    session_id="cancel-chat",
                    message="stop this run",
                    model="test-model",
                )
            )
            body = response.body_iterator
            for _ in range(4):
                await body.__anext__()
            await body.aclose()
            self.assertFalse(run.cancelled)
            status_route = next(
                route for route in app.routes
                if getattr(route, "path", None) == "/api/chats/{session_id}/run"
            )
            status = await status_route.endpoint(session_id="cancel-chat")
            self.assertTrue(status["active"])
            self.assertIsInstance(status["started_at"], (int, float))
            self.assertEqual(status["partial_text"], "Partial answer")
            self.assertTrue(
                any(event["title"] == "Writing response" for event in status["workflow_events"])
            )
            active_run = app.state.active_runs["cancel-chat"]
            run.allow_finish.set()
            await active_run.task
            self.assertNotIn("cancel-chat", app.state.active_runs)
            status = await status_route.endpoint(session_id="cancel-chat")
            self.assertFalse(status["active"])
            self.assertIsInstance(status["started_at"], (int, float))
            self.assertEqual(status["partial_text"], "")
            self.assertGreaterEqual(status["workflow_cursor"], 4)
            self.assertEqual(status["workflow_events"][-1]["title"], "Response complete")
            latest = await status_route.endpoint(
                session_id="cancel-chat",
                after=status["workflow_cursor"] - 1,
            )
            self.assertEqual(
                [event["title"] for event in latest["workflow_events"]],
                ["Response complete"],
            )
            self.assertEqual(
                [
                    (message["role"], message["content"])
                    for message in app.state.store.list_messages("cancel-chat")
                ],
                [
                    ("user", "stop this run"),
                    ("assistant", "Partial answer complete"),
                ],
            )
            app.state.store.close()

    async def test_sensitive_action_waits_for_one_time_dashboard_approval(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(Path(directory) / "dashboard.sqlite3")
            app.state.store.set_permission_mode("manual")

            class ApprovalRun:
                final_output = "The action is complete."
                approved = None

                async def request_action(self):
                    self.approved = await request_tool_approval(
                        "execute_command",
                        {"command": ["python", "--version"]},
                    )

                async def stream_events(self):
                    await self.approval_task
                    if False:
                        yield None

            run = ApprovalRun()

            class ApprovalClient:
                async def chat_box(self, *args, **kwargs):
                    run.approval_task = asyncio.create_task(run.request_action())
                    return run

            app.state.client = ApprovalClient()
            chat_route = next(
                route for route in app.routes
                if getattr(route, "path", None) == "/api/chat"
            )
            response = await chat_route.endpoint(
                ChatRequest(
                    session_id="approval-chat",
                    message="Run a command",
                    model="test-model",
                )
            )
            body = response.body_iterator
            approval_event = None
            for _ in range(6):
                payload = await asyncio.wait_for(body.__anext__(), timeout=1)
                event = json.loads(payload[6:].strip())
                if event["type"] == "approval_required":
                    approval_event = event["approval"]
                    break

            self.assertIsNotNone(approval_event)
            self.assertIsNone(run.approved)
            status_route = next(
                route for route in app.routes
                if getattr(route, "path", None) == "/api/chats/{session_id}/run"
            )
            status = await status_route.endpoint(session_id="approval-chat")
            self.assertEqual(status["pending_approvals"], [approval_event])

            approve_route = next(
                route for route in app.routes
                if getattr(route, "path", None)
                == "/api/chats/{session_id}/approvals/{approval_id}"
            )
            result = await approve_route.endpoint(
                session_id="approval-chat",
                approval_id=approval_event["id"],
                request=ToolApprovalDecision(approved=True),
            )
            self.assertEqual(result, {"approved": True})

            async for _ in body:
                pass
            self.assertTrue(run.approved)
            self.assertEqual(
                app.state.store.list_messages("approval-chat")[-1]["content"],
                "The action is complete.",
            )
            app.state.store.close()

    async def test_stopping_run_cancels_pending_approval(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(Path(directory) / "dashboard.sqlite3")
            app.state.store.set_permission_mode("manual")

            class ApprovalRun:
                final_output = ""
                cancelled = False

                async def request_action(self):
                    await request_tool_approval(
                        "execute_command",
                        {"command": ["python", "--version"]},
                    )

                async def stream_events(self):
                    await self.approval_task
                    if False:
                        yield None

                def cancel(self):
                    self.cancelled = True
                    self.approval_task.cancel()

            run = ApprovalRun()

            class ApprovalClient:
                async def chat_box(self, *args, **kwargs):
                    run.approval_task = asyncio.create_task(run.request_action())
                    return run

            app.state.client = ApprovalClient()
            chat_route = next(
                route for route in app.routes
                if getattr(route, "path", None) == "/api/chat"
            )
            response = await chat_route.endpoint(
                ChatRequest(
                    session_id="pending-approval-stop",
                    message="Run a command",
                    model="test-model",
                )
            )
            body = response.body_iterator
            for _ in range(6):
                payload = await asyncio.wait_for(body.__anext__(), timeout=1)
                event = json.loads(payload[6:].strip())
                if event["type"] == "approval_required":
                    break
            else:
                self.fail("Run did not request approval")

            stop_route = next(
                route for route in app.routes
                if getattr(route, "path", None) == "/api/chats/{session_id}/stop"
            )
            self.assertEqual(
                await stop_route.endpoint(session_id="pending-approval-stop"),
                {"stopped": True},
            )
            self.assertTrue(run.cancelled)
            async for _ in body:
                pass
            status_route = next(
                route for route in app.routes
                if getattr(route, "path", None) == "/api/chats/{session_id}/run"
            )
            status = await status_route.endpoint(
                session_id="pending-approval-stop",
            )
            self.assertEqual(status["pending_approvals"], [])
            app.state.store.close()

    async def test_stop_endpoint_cancels_background_run_and_saves_partial_answer(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(Path(directory) / "dashboard.sqlite3")
            run = CancellableRun()

            class CancellableClient:
                async def chat_box(self, *args, **kwargs):
                    return run

            app.state.client = CancellableClient()
            chat_route = next(
                route for route in app.routes
                if getattr(route, "path", None) == "/api/chat"
            )
            response = await chat_route.endpoint(
                ChatRequest(
                    session_id="stop-chat",
                    message="stop this run",
                    model="test-model",
                )
            )
            body = response.body_iterator
            for _ in range(4):
                await body.__anext__()
            stop_route = next(
                route for route in app.routes
                if getattr(route, "path", None) == "/api/chats/{session_id}/stop"
            )
            self.assertEqual(
                await stop_route.endpoint(session_id="stop-chat"),
                {"stopped": True},
            )
            self.assertTrue(run.cancelled)
            self.assertEqual(
                [
                    (message["role"], message["content"])
                    for message in app.state.store.list_messages("stop-chat")
                ],
                [
                    ("user", "stop this run"),
                    ("assistant", "Partial answer"),
                ],
            )
            async for _ in body:
                pass
            app.state.store.close()

    async def test_editing_chat_turn_resends_and_drops_later_turns(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(Path(directory) / "dashboard.sqlite3")
            with TestClient(app, base_url="http://127.0.0.1") as client:
                create_test_profile(client)
                app.state.client = FakeClient(app.state.store)
                for message in ("first prompt", "later prompt"):
                    response = client.post(
                        "/api/chat",
                        json={
                            "session_id": "edit-chat",
                            "message": message,
                            "model": "test-model",
                        },
                    )
                    self.assertEqual(response.status_code, 200)

                edited = client.post(
                    "/api/chat",
                    json={
                        "session_id": "edit-chat",
                        "message": "corrected prompt",
                        "model": "test-model",
                        "edit_index": 0,
                    },
                )
                self.assertEqual(edited.status_code, 200)
                messages = client.get("/api/chats/edit-chat/messages").json()["messages"]
                self.assertEqual(
                    [(item["role"], item["content"]) for item in messages],
                    [
                        ("user", "corrected prompt"),
                        ("assistant", "Hello from Mindchan"),
                    ],
                )
                items = await app.state.store.get_session(
                    "edit-chat",
                    "dashboard",
                ).get_items()
                self.assertEqual(len(items), 2)
                self.assertEqual(items[0]["content"], "corrected prompt")

    def test_provider_is_saved_to_credentials_and_restored_after_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dashboard.sqlite3"
            credentials = FakeCredentials()
            app = create_app(path, credentials=credentials)
            with TestClient(app, base_url="http://127.0.0.1") as client:
                create_test_profile(client)
                configured = client.post(
                    "/api/configure",
                    json={
                        "base_url": "https://api.example.test/v1",
                        "api_key": "do-not-return-this-key",
                        "model": "sample-model",
                    },
                )
                self.assertEqual(configured.status_code, 200)
                self.assertNotIn("do-not-return-this-key", configured.text)
                self.assertNotIn("do-not-return-this-key", client.get("/api/status").text)
                self.assertEqual(
                    client.post("/api/model", json={"model": "updated-model"}).status_code,
                    200,
                )

            restarted = create_app(path, credentials=credentials)
            with TestClient(restarted, base_url="http://127.0.0.1") as client:
                status = client.get("/api/status").json()
                self.assertTrue(status["configured"])
                self.assertTrue(status["has_provider"])
                self.assertTrue(status["profile_exists"])
                self.assertFalse(status["authenticated"])
                self.assertEqual(status["model"], "updated-model")
                self.assertEqual(status["base_url"], "https://api.example.test/v1")
                self.assertEqual(status["permission"], "auto")
                self.assertEqual(client.get("/api/chats").status_code, 401)

    def test_permission_mode_defaults_to_auto_and_persists(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dashboard.sqlite3"
            app = create_app(path)
            with TestClient(app, base_url="http://127.0.0.1") as client:
                create_test_profile(client)
                self.assertEqual(client.get("/api/status").json()["permission"], "auto")
                response = client.post(
                    "/api/permission",
                    json={"permission": "manual"},
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {"permission": "manual"})
                self.assertEqual(
                    client.post(
                        "/api/permission",
                        json={"permission": "always"},
                    ).status_code,
                    422,
                )

            restarted = create_app(path)
            with TestClient(restarted, base_url="http://127.0.0.1") as client:
                self.assertEqual(client.get("/api/status").json()["permission"], "manual")

    def test_existing_provider_can_be_identified_without_available_credential(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dashboard.sqlite3"
            SQLiteStore(path).set_provider("https://api.example.test/v1", "sample-model")
            app = create_app(path, credentials=FakeCredentials())
            with TestClient(app, base_url="http://127.0.0.1") as client:
                status = client.get("/api/status").json()
                self.assertFalse(status["configured"])
                self.assertTrue(status["has_provider"])

    def test_multiple_file_attachments_are_sent_to_the_agent_and_deletable(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(Path(directory) / "dashboard.sqlite3")
            with TestClient(app, base_url="http://127.0.0.1") as client:
                create_test_profile(client)
                fake_client = FakeClient(app.state.store)
                app.state.client = fake_client
                response = client.post(
                    "/api/chat",
                    json={
                        "session_id": "files",
                        "message": "Summarize these",
                        "model": "test-model",
                        "attachments": [
                            {
                                "file_name": "notes.txt",
                                "mime_type": "text/plain",
                                "data": base64.b64encode(b"project notes").decode(),
                            },
                            {
                                "file_name": "pixel.png",
                                "mime_type": "image/png",
                                "data": base64.b64encode(b"image bytes").decode(),
                            },
                        ],
                    },
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(fake_client.last_input[0]["role"], "user")
                blocks = fake_client.last_input[0]["content"]
                self.assertTrue(any("project notes" in block.get("text", "") for block in blocks))
                self.assertTrue(any(block.get("type") == "input_image" for block in blocks))
                message = client.get("/api/chats/files/messages").json()["messages"][0]
                self.assertEqual(len(message["attachments"]), 2)

                memory = app.state.store.add_memory("dashboard", "Temporary fact")
                deleted = client.delete(f"/api/memories/{memory['id']}")
                self.assertEqual(deleted.status_code, 200)
                remaining = client.get("/api/memories").json()["memories"]
                self.assertEqual(len(remaining), 1)
                self.assertIn("User profile: Name: Test User", remaining[0]["content"])
                self.assertEqual(
                    client.delete(f"/api/memories/{remaining[0]['id']}").status_code,
                    200,
                )
                self.assertEqual(client.get("/api/memories").json()["memories"], [])

    def test_code_mode_scopes_workspace_to_selected_directory(self):
        import mindchan.tools.system as system_tools

        original_workspace = system_tools.WORKSPACE
        try:
            with tempfile.TemporaryDirectory() as directory:
                app = create_app(Path(directory) / "dashboard.sqlite3")
                project_dir = Path(directory) / "project"
                project_dir.mkdir()
                with TestClient(app, base_url="http://127.0.0.1") as client:
                    create_test_profile(client)

                    status = client.get("/api/status").json()
                    self.assertEqual(status["mode"], "normal")
                    self.assertIsNone(status["code_directory"])

                    response = client.post(
                        "/api/mode",
                        json={"mode": "code", "code_directory": str(project_dir)},
                    )
                    self.assertEqual(response.status_code, 200)
                    body = response.json()
                    self.assertEqual(body["mode"], "code")
                    self.assertEqual(body["code_directory"], str(project_dir.resolve()))
                    self.assertEqual(system_tools.WORKSPACE, project_dir.resolve())

                    missing = client.post(
                        "/api/mode",
                        json={
                            "mode": "code",
                            "code_directory": str(Path(directory) / "missing"),
                        },
                    )
                    self.assertEqual(missing.status_code, 422)

                    response = client.post("/api/mode", json={"mode": "normal"})
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json()["mode"], "normal")
                    self.assertEqual(system_tools.WORKSPACE, Path(".").resolve())
        finally:
            system_tools.WORKSPACE = original_workspace

    def test_code_mode_requires_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(Path(directory) / "dashboard.sqlite3")
            with TestClient(app, base_url="http://127.0.0.1") as client:
                create_test_profile(client)
                response = client.post("/api/mode", json={"mode": "code"})
                self.assertEqual(response.status_code, 422)

    def test_workspace_tree_preview_and_path_boundaries(self):
        import mindchan.tools.system as system_tools

        original_workspace = system_tools.WORKSPACE
        try:
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory) / "project"
                (root / "src").mkdir(parents=True)
                (root / "src" / "main.py").write_text("print('hello')\n", encoding="utf-8")
                (root / "README.md").write_text("# Project\n", encoding="utf-8")
                (root / ".git").mkdir()
                (root / ".git" / "config").write_text("ignored", encoding="utf-8")
                outside = Path(directory) / "outside.txt"
                outside.write_text("outside workspace", encoding="utf-8")

                app = create_app(Path(directory) / "dashboard.sqlite3")
                with TestClient(app, base_url="http://127.0.0.1") as client:
                    create_test_profile(client)
                    selected = client.post(
                        "/api/mode",
                        json={"mode": "code", "code_directory": str(root)},
                    )
                    self.assertEqual(selected.status_code, 200)

                    top_level = client.get("/api/workspace/tree").json()["entries"]
                    self.assertEqual(
                        [(entry["name"], entry["is_dir"]) for entry in top_level],
                        [("src", True), ("README.md", False)],
                    )
                    nested = client.get("/api/workspace/tree", params={"path": "src"})
                    self.assertEqual(nested.status_code, 200)
                    self.assertEqual(nested.json()["entries"][0]["path"], "src/main.py")

                    preview = client.get(
                        "/api/workspace/file",
                        params={"path": "src/main.py"},
                    )
                    self.assertEqual(preview.status_code, 200)
                    self.assertEqual(
                        preview.json()["content"].replace("\r\n", "\n"),
                        "print('hello')\n",
                    )
                    self.assertEqual(preview.json()["name"], "main.py")

                    traversal = client.get(
                        "/api/workspace/file",
                        params={"path": "../outside.txt"},
                    )
                    self.assertEqual(traversal.status_code, 403)
                    absolute = client.get(
                        "/api/workspace/tree",
                        params={"path": str(outside.parent)},
                    )
                    self.assertEqual(absolute.status_code, 403)
        finally:
            system_tools.WORKSPACE = original_workspace

    def test_workspace_preview_rejects_large_and_binary_files(self):
        import mindchan.tools.system as system_tools

        original_workspace = system_tools.WORKSPACE
        try:
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory) / "project"
                root.mkdir()
                (root / "large.txt").write_bytes(b"x" * (512 * 1024 + 1))
                (root / "image.bin").write_bytes(b"\x00\x01\x02")
                app = create_app(Path(directory) / "dashboard.sqlite3")
                with TestClient(app, base_url="http://127.0.0.1") as client:
                    create_test_profile(client)
                    client.post(
                        "/api/mode",
                        json={"mode": "code", "code_directory": str(root)},
                    )
                    large = client.get("/api/workspace/file", params={"path": "large.txt"})
                    binary = client.get("/api/workspace/file", params={"path": "image.bin"})
                    self.assertEqual(large.status_code, 413)
                    self.assertEqual(binary.status_code, 415)
        finally:
            system_tools.WORKSPACE = original_workspace

    def test_workspace_folder_creation_and_native_picker(self):
        from mindchan.dashboard import WorkspacePickerError

        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory) / "projects"
            parent.mkdir()
            app = create_app(Path(directory) / "dashboard.sqlite3")
            with TestClient(app, base_url="http://127.0.0.1") as client:
                create_test_profile(client)
                with patch(
                    "mindchan.dashboard._pick_workspace_directory",
                    return_value=str(parent),
                ):
                    picked = client.post("/api/workspace/pick")
                self.assertEqual(picked.status_code, 200)
                self.assertEqual(picked.json()["path"], str(parent.resolve()))

                created = client.post(
                    "/api/workspace/create-folder",
                    json={"parent_path": str(parent), "name": "new-project"},
                )
                self.assertEqual(created.status_code, 200)
                self.assertTrue((parent / "new-project").is_dir())
                duplicate = client.post(
                    "/api/workspace/create-folder",
                    json={"parent_path": str(parent), "name": "new-project"},
                )
                self.assertEqual(duplicate.status_code, 409)
                traversal = client.post(
                    "/api/workspace/create-folder",
                    json={"parent_path": str(parent), "name": "../escape"},
                )
                self.assertEqual(traversal.status_code, 422)
                with patch(
                    "mindchan.dashboard._pick_workspace_directory",
                    side_effect=WorkspacePickerError("picker unavailable"),
                ):
                    unavailable = client.post("/api/workspace/pick")
                self.assertEqual(unavailable.status_code, 503)

    def test_last_workspace_is_remembered_but_requires_unlock(self):
        import mindchan.tools.system as system_tools

        original_workspace = system_tools.WORKSPACE
        try:
            with tempfile.TemporaryDirectory() as directory:
                database = Path(directory) / "dashboard.sqlite3"
                project = Path(directory) / "project"
                project.mkdir()
                app = create_app(database)
                with TestClient(app, base_url="http://127.0.0.1") as client:
                    create_test_profile(client)
                    self.assertIsNone(client.get("/api/status").json()["last_workspace"])
                    selected = client.post(
                        "/api/mode",
                        json={"mode": "code", "code_directory": str(project)},
                    )
                    self.assertEqual(selected.status_code, 200)
                    client.post("/api/auth/logout")
                    locked_status = client.get("/api/status").json()
                    self.assertIsNone(locked_status["code_directory"])
                    self.assertIsNone(locked_status["last_workspace"])

                restarted = create_app(database)
                with TestClient(restarted, base_url="http://127.0.0.1") as client:
                    self.assertIsNone(client.get("/api/status").json()["last_workspace"])
                    login = client.post(
                        "/api/auth/login",
                        json={"password": "test-profile-password"},
                    )
                    self.assertEqual(login.status_code, 200)
                    status = client.get("/api/status").json()
                    self.assertEqual(status["last_workspace"], str(project.resolve()))
        finally:
            system_tools.WORKSPACE = original_workspace


if __name__ == "__main__":
    unittest.main()
