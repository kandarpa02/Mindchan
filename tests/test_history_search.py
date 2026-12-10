import json
import tempfile
import unittest
from pathlib import Path

from mindchan.agents.storage import InMemoryStore, SQLiteStore
from mindchan.tools.history import build_search_history_tool


class HistorySearchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = SQLiteStore(Path(self.temp.name) / "sessions.sqlite3")

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_searches_messages_across_sessions(self):
        self.store.save_message("one", "user", "We decided to use Postgres for storage.")
        self.store.save_message("one", "assistant", "Postgres it is.")
        self.store.save_message("two", "user", "Unrelated note about fonts.")
        results = self.store.search_history("postgres storage")
        self.assertTrue(results)
        self.assertEqual(results[0]["session_id"], "one")
        self.assertEqual(results[0]["role"], "user")
        self.assertIn("Postgres", results[0]["snippet"])

    def test_session_filter_and_limit(self):
        for index in range(6):
            self.store.save_message("one", "user", f"release checklist item {index}")
        self.store.save_message("two", "user", "release checklist elsewhere")
        results = self.store.search_history("release checklist", session_id="one", limit=3)
        self.assertEqual(len(results), 3)
        self.assertTrue(all(item["session_id"] == "one" for item in results))
        only_two = self.store.search_history("release checklist", session_id="two")
        self.assertEqual([item["session_id"] for item in only_two], ["two"])

    def test_empty_query_returns_nothing(self):
        self.store.save_message("one", "user", "Some content")
        self.assertEqual(self.store.search_history("   "), [])

    async def test_history_tool_returns_results(self):
        self.store.save_message("one", "user", "Remember the deploy window is Friday.")
        tool = build_search_history_tool(self.store)
        result = json.loads(
            await tool.on_invoke_tool(None, '{"query":"deploy window"}')
        )
        self.assertEqual(result["results"][0]["session_id"], "one")
        self.assertIn("evidence", result["note"])

    async def test_in_memory_store_supports_history(self):
        store = InMemoryStore()
        session = store.get_session("one", "local")
        await session.add_items([
            {"type": "message", "role": "user", "content": "The release is Friday."},
        ])
        results = store.search_history("release Friday")
        self.assertEqual(results[0]["session_id"], "one")


if __name__ == "__main__":
    unittest.main()
