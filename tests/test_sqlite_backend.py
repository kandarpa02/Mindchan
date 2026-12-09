import tempfile
import unittest
from pathlib import Path

from mindchan.workspace.sqlite_backend import SQLiteBackend


class SQLiteBackendTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.backend = SQLiteBackend(Path(self.temp.name) / "test.sqlite3")
        self.backend.create()

    def tearDown(self):
        self.temp.cleanup()

    def test_schema_rebuild_preserves_data_and_constraints(self):
        self.backend.execute_operations([{
            "action": "create_table", "table": "people",
            "columns": [
                {"name": "id", "type": "INTEGER", "primary_key": True, "autoincrement": True},
                {"name": "email", "type": "TEXT", "unique": True, "not_null": True},
                {"name": "old_name", "type": "TEXT", "default": "unknown"},
            ],
        }])
        self.backend.execute_operations([{
            "action": "insert", "table": "people",
            "records": [{"email": "a@example.com", "old_name": "Alice"}],
        }])
        self.backend.execute_operations([{
            "action": "alter_table", "table": "people",
            "changes": [{"action": "rename_column", "column": "old_name", "new_name": "display_name"}],
        }])
        described = self.backend.describe_table("people")
        self.assertIn("display_name", [column["name"] for column in described["columns"]])
        rows = self.backend.execute_operations([{"action": "query", "table": "people"}])[0]["rows"]
        self.assertEqual(rows[0]["display_name"], "Alice")
        self.backend.execute_operations([{
            "action": "alter_table", "table": "people",
            "changes": [{"action": "drop_column", "column": "display_name"}],
        }])
        self.assertEqual(self.backend.describe_table("people")["row_count"], 1)

    def test_composite_primary_key_and_injection_rejection(self):
        self.backend.execute_operations([{
            "action": "create_table", "table": "membership",
            "columns": [
                {"name": "user_id", "type": "INTEGER", "primary_key": True},
                {"name": "group_id", "type": "INTEGER", "primary_key": True},
                {"name": "role", "type": "TEXT"},
            ],
        }])
        described = self.backend.describe_table("membership")
        self.assertEqual(sum(column["pk"] > 0 for column in described["columns"]), 2)
        for operation in (
            {"action": "query", "table": "membership; DROP TABLE x"},
            {"action": "create_table", "table": "safe", "columns": [{"name": "x); DROP TABLE membership;--", "type": "TEXT"}]},
            {"action": "create_table", "table": "safe", "columns": [{"name": "x", "type": "TEXT; DROP TABLE membership"}]},
        ):
            with self.assertRaises(ValueError):
                self.backend.execute_operations([operation])

    def test_row_cap_and_parameterized_filters(self):
        self.backend.execute_operations([
            {"action": "create_table", "table": "items", "columns": [{"name": "value", "type": "TEXT"}]},
            {"action": "insert", "table": "items", "records": [{"value": f"value-{index}"} for index in range(60)]},
        ])
        result = self.backend.execute_operations([{"action": "query", "table": "items"}])[0]
        self.assertEqual(result["count"], 50)
        self.assertTrue(result["truncated"])
        filtered = self.backend.execute_operations([{
            "action": "query", "table": "items",
            "filters": [{"column": "value", "op": "=", "value": "x' OR 1=1 --"}],
        }])[0]
        self.assertEqual(filtered["count"], 0)

    def test_bulk_update_and_delete_limits(self):
        self.backend.execute_operations([
            {"action": "create_table", "table": "items", "columns": [{"name": "value", "type": "INTEGER"}]},
            {"action": "insert", "table": "items", "records": [{"value": index} for index in range(5)]},
        ])
        updated = self.backend.execute_operations([{
            "action": "update", "table": "items", "values": {"value": 99},
            "filters": [{"column": "value", "op": "gte", "value": 0}], "limit": 2,
        }])[0]
        self.assertEqual(updated["updated"], 2)
        deleted = self.backend.execute_operations([{
            "action": "delete", "table": "items", "filters": [{"column": "value", "op": "gte", "value": 0}], "limit": 2,
        }])[0]
        self.assertEqual(deleted["deleted"], 2)
        self.assertEqual(self.backend.execute_operations([{"action": "count", "table": "items"}])[0]["count"], 3)


if __name__ == "__main__":
    unittest.main()
