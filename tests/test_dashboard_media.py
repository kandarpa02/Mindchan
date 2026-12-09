from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from mindchan.agents.storage import SQLiteStore
from mindchan.dashboard import _workspace_references, create_app
from mindchan.workspace.paths import database_root
from tests.test_dashboard_storage import create_test_profile


class DashboardMediaTests(unittest.TestCase):
    def test_workspace_media_is_saved_streamed_and_restored(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory) / "workspace"
            video = workspace / "python_tasks" / "video clip.mp4"
            video.parent.mkdir(parents=True)
            video.write_bytes(b"0123456789abcdef")
            answer = "Downloaded `python_tasks/video clip.mp4`."

            class MediaRun:
                final_output = answer

                async def stream_events(self):
                    if False:
                        yield None

            class MediaClient:
                async def chat_box(self, *args, **kwargs):
                    return MediaRun()

            app = create_app(workspace / "dashboard.sqlite3", allow_remote=True)
            with (
                patch("mindchan.tools.system.WORKSPACE", workspace),
                TestClient(app, base_url="http://192.168.1.20:3940") as client,
            ):
                create_test_profile(client)
                app.state.client = MediaClient()
                response = client.post(
                    "/api/chat",
                    json={"session_id": "media", "message": "Download it", "model": "test"},
                )
                self.assertEqual(response.status_code, 200)
                self.assertIn('"type": "markdown"', response.text)
                self.assertIn('"source": "workspace"', response.text)
                messages = client.get("/api/chats/media/messages").json()["messages"]
                media = messages[-1]["attachments"]
                self.assertEqual(media, [{
                    "file_name": "video clip.mp4",
                    "mime_type": "video/mp4",
                    "source": "workspace",
                    "workspace_path": "python_tasks/video clip.mp4",
                }])

                served = client.get("/api/files/content", params={"path": media[0]["workspace_path"]})
                self.assertEqual(served.status_code, 200)
                self.assertEqual(served.content, video.read_bytes())
                self.assertEqual(served.headers["content-type"], "video/mp4")
                self.assertTrue(served.headers["content-disposition"].startswith("inline;"))
                self.assertEqual(served.headers["x-content-type-options"], "nosniff")
                partial = client.get(
                    "/api/files/content",
                    params={"path": media[0]["workspace_path"]},
                    headers={"Range": "bytes=2-5"},
                )
                self.assertEqual(partial.status_code, 206)
                self.assertEqual(partial.content, b"2345")
                self.assertEqual(partial.headers["content-range"], "bytes 2-5/16")
                download = client.get(
                    "/api/files/content",
                    params={"path": media[0]["workspace_path"], "download": "1"},
                )
                self.assertTrue(download.headers["content-disposition"].startswith("attachment;"))
                self.assertIn("video%20clip.mp4", download.headers["content-disposition"])
                script = client.get("/static/app.js").text
                self.assertIn("new URLSearchParams({path})", script)
                self.assertIn('return `/api/files/content?${parameters}`', script)
                self.assertIn('node("img", "media-image")', script)
                self.assertIn('player.controls = true', script)
                self.assertIn('player.preload = "metadata"', script)

    def test_file_routes_require_unlock_and_workspace_access(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            workspace = root / "workspace"
            workspace.mkdir()
            target = workspace / "image.png"
            target.write_bytes(b"png")
            outside = root / "outside.mp4"
            outside.write_bytes(b"outside")
            protected = database_root(workspace) / "private.txt"
            protected.parent.mkdir(parents=True, exist_ok=True)
            protected.write_bytes(b"private")
            app = create_app(workspace / "dashboard.sqlite3")
            with (
                patch("mindchan.tools.system.WORKSPACE", workspace),
                TestClient(app, base_url="http://127.0.0.1") as client,
            ):
                url = "/api/files/content?path=image.png"
                self.assertEqual(client.get(url).status_code, 401)
                create_test_profile(client)
                self.assertEqual(client.get(url).status_code, 200)
                self.assertEqual(
                    client.get("/api/files/content", params={"path": str(outside)}).status_code,
                    403,
                )
                self.assertEqual(
                    client.get("/api/files/content", params={"path": "../outside.mp4"}).status_code,
                    403,
                )
                self.assertEqual(
                    client.get("/api/files/content", params={"path": str(protected)}).status_code,
                    403,
                )
                self.assertEqual(
                    client.get("/api/files/content", params={"path": "missing.mp4"}).status_code,
                    404,
                )
                html_file = workspace / "page.html"
                html_file.write_text("<script>alert(1)</script>", encoding="utf-8")
                response = client.get("/api/files/content", params={"path": "page.html"})
                self.assertEqual(response.headers["content-type"], "application/octet-stream")
                self.assertTrue(response.headers["content-disposition"].startswith("attachment;"))

    def test_uploaded_images_have_preview_and_download_routes(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(Path(directory) / "dashboard.sqlite3")
            with TestClient(app, base_url="http://127.0.0.1") as client:
                create_test_profile(client)
                store = app.state.store
                store.save_message(
                    "upload", "user", "Look at this",
                    attachments=[{
                        "file_name": "pixel.png", "mime_type": "image/png", "content": b"png data",
                    }],
                )
                store.touch_chat("upload", "Upload")
                attachment = store.list_messages("upload")[0]["attachments"][0]
                self.assertEqual(attachment["source"], "upload")
                self.assertIsInstance(attachment["id"], int)
                preview = client.get(f"/api/attachments/{attachment['id']}/content")
                self.assertEqual(preview.status_code, 200)
                self.assertEqual(preview.content, b"png data")
                self.assertEqual(preview.headers["content-type"], "image/png")
                download = client.get(f"/api/attachments/{attachment['id']}/content?download=1")
                self.assertTrue(download.headers["content-disposition"].startswith("attachment;"))
                client.post("/api/auth/logout")
                self.assertEqual(
                    client.get(f"/api/attachments/{attachment['id']}/content").status_code, 401,
                )

    def test_legacy_assistant_paths_gain_references_when_chat_is_opened(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            image = workspace / "python_tasks" / "legacy.png"
            image.parent.mkdir()
            image.write_bytes(b"legacy image")
            app = create_app(workspace / "dashboard.sqlite3")
            with (
                patch("mindchan.tools.system.WORKSPACE", workspace),
                TestClient(app, base_url="http://127.0.0.1") as client,
            ):
                create_test_profile(client)
                app.state.store.save_message(
                    "legacy-chat", "assistant", "Saved `python_tasks/legacy.png`.",
                )
                messages = client.get("/api/chats/legacy-chat/messages").json()["messages"]
                self.assertEqual(messages[0]["attachments"], [{
                    "file_name": "legacy.png",
                    "mime_type": "image/png",
                    "source": "workspace",
                    "workspace_path": "python_tasks/legacy.png",
                }])
                self.assertEqual(len(app.state.store.list_messages("legacy-chat")[0]["attachments"]), 1)

    def test_only_existing_backticked_workspace_files_become_media(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            (workspace / "python_tasks").mkdir()
            (workspace / "python_tasks" / "one.mp4").write_bytes(b"video")
            content = (
                "Use `python_tasks/one.mp4`, not python_tasks/one.mp4. "
                "Missing `python_tasks/missing.mp4`. "
                "Outside `../outside.mp4`. "
                "Again `python_tasks/one.mp4`.\n"
                "```text\n`python_tasks/one.mp4`\n```\n"
                "Unclosed `python_tasks/one.mp4."
            )
            with patch("mindchan.tools.system.WORKSPACE", workspace):
                references = _workspace_references(content)
            self.assertEqual(len(references), 1)
            self.assertEqual(references[0]["workspace_path"], "python_tasks/one.mp4")

    def test_legacy_upload_schema_is_migrated_without_losing_content(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dashboard.sqlite3"
            connection = sqlite3.connect(path)
            with connection:
                connection.executescript("""
                    CREATE TABLE dashboard_messages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        session_id TEXT NOT NULL,
                        role TEXT NOT NULL,
                        content TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    INSERT INTO dashboard_messages
                        (session_id, role, content, created_at)
                    VALUES ('legacy', 'user', 'image', 'now');
                    CREATE TABLE dashboard_attachments (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        message_id INTEGER NOT NULL REFERENCES dashboard_messages(id) ON DELETE CASCADE,
                        file_name TEXT NOT NULL,
                        mime_type TEXT NOT NULL,
                        content BLOB NOT NULL
                    );
                    INSERT INTO dashboard_attachments
                        (message_id, file_name, mime_type, content)
                    VALUES (1, 'old.png', 'image/png', x'706e67');
                """)
            connection.close()
            store = SQLiteStore(path)
            attachment = store.list_messages("legacy")[0]["attachments"][0]
            self.assertEqual(attachment["source"], "upload")
            self.assertEqual(store.get_attachment(attachment["id"])["content"], b"png")
            store.close()


if __name__ == "__main__":
    unittest.main()
