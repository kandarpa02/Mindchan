import tempfile
import unittest
from pathlib import Path

from mindchan.tools.approval import (
    use_medium_risk_policy,
    use_tool_approval_handler,
    use_tool_permission_mode,
)
from mindchan.workspace.service import WorkspaceDatabaseService


class WorkspaceServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temp.name)
        self.service = WorkspaceDatabaseService("alice", self.workspace)
        self.medium = use_medium_risk_policy("auto")
        self.medium.__enter__()

    async def asyncTearDown(self):
        self.medium.__exit__(None, None, None)
        self.temp.cleanup()

    async def test_persistence_deduplication_and_isolation(self):
        created = await self.service.execute({"action": "create_database", "database": "contacts"})
        self.assertTrue(created["created"])
        await self.service.execute({
            "action": "create_table", "database": "contacts", "table": "people",
            "columns": [
                {"name": "id", "type": "INTEGER", "primary_key": True, "autoincrement": True},
                {"name": "email", "type": "TEXT", "unique": True, "not_null": True},
                {"name": "name", "type": "TEXT"},
            ],
        })
        await self.service.execute({
            "action": "upsert", "database": "contacts", "table": "people",
            "records": [{"email": "a@example.com", "name": "Alice"}],
            "conflict": "update", "conflict_keys": ["email"],
        })
        await self.service.execute({
            "action": "upsert", "database": "contacts", "table": "people",
            "records": [{"email": "a@example.com", "name": "Alice Updated"}],
            "conflict": "update", "conflict_keys": ["email"],
        })

        later = WorkspaceDatabaseService("alice", self.workspace)
        queried = await later.execute({
            "action": "query", "database": "contacts", "table": "people",
            "filters": [{"column": "email", "op": "=", "value": "a@example.com"}],
        })
        self.assertEqual(queried["count"], 1)
        self.assertEqual(queried["rows"][0]["name"], "Alice Updated")

        other = WorkspaceDatabaseService("bob", self.workspace)
        self.assertEqual((await other.execute({"action": "list_databases"}))["databases"], [])
        with self.assertRaises(ValueError):
            await other.execute({"action": "describe_database", "database": "contacts"})

    async def test_transaction_rolls_back(self):
        await self.service.execute({"action": "create_database", "database": "ledger"})
        await self.service.execute({
            "action": "create_table", "database": "ledger", "table": "entries",
            "columns": [{"name": "id", "type": "INTEGER", "primary_key": True},
                        {"name": "value", "type": "TEXT", "not_null": True}],
        })
        with self.assertRaises(Exception):
            await self.service.execute({
                "action": "transaction", "database": "ledger", "operations": [
                    {"action": "insert", "table": "entries", "records": [{"id": 1, "value": "ok"}]},
                    {"action": "insert", "table": "entries", "records": [{"id": 2, "value": None}]},
                ],
            })
        result = await self.service.execute({"action": "count", "database": "ledger", "table": "entries"})
        self.assertEqual(result["count"], 0)

    async def test_destructive_operation_requires_approval_and_creates_backup(self):
        await self.service.execute({"action": "create_database", "database": "private"})
        await self.service.execute({
            "action": "create_table", "database": "private", "table": "items",
            "columns": [{"name": "id", "type": "INTEGER", "primary_key": True}],
        })
        with self.assertRaises(PermissionError):
            await self.service.execute({"action": "drop_table", "database": "private", "table": "items"})
        self.assertEqual(len((await self.service.execute({"action": "list_tables", "database": "private"}))["tables"]), 1)

        requests = []
        async def approve(request):
            requests.append(request)
            self.assertEqual(request.risk, "high")
            return True
        with use_tool_approval_handler(approve):
            result = await self.service.execute({"action": "drop_table", "database": "private", "table": "items"})
        self.assertTrue(result["dropped"])
        self.assertTrue(result["backup"])
        backup_path = self.service.root / result["backup"]["path"]
        self.assertTrue(backup_path.is_file())
        self.assertTrue(self.service.registry.audit_history())

    async def test_request_approval_is_exact_and_single_use(self):
        await self.service.execute({"action": "create_database", "database": "items"})
        await self.service.execute({
            "action": "create_table", "database": "items", "table": "records",
            "columns": [{"name": "id", "type": "INTEGER", "primary_key": True}],
        })
        metadata = self.service.registry.get_database("items")
        operation = {"action": "drop_table", "database": "items", "table": "records"}
        parameters = {**operation, "database_id": metadata["id"]}
        target = f"workspace://alice/{metadata['id']}/records"
        async def approve(_request):
            return True
        with use_tool_approval_handler(approve):
            token = await self.service.approvals.request(
                "manage_database.drop_table", target, parameters, "high", "Drops records."
            )
            result = await self.service.execute({**operation, "approval_id": token["id"]})
        self.assertTrue(result["dropped"])
        with self.assertRaises(PermissionError):
            await self.service.execute({**operation, "approval_id": token["id"]})

    async def test_medium_policy_and_rejection(self):
        self.medium.__exit__(None, None, None)
        self.medium = use_medium_risk_policy("manual")
        self.medium.__enter__()
        with self.assertRaises(PermissionError):
            await self.service.execute({"action": "create_database", "database": "blocked"})
        async def deny(_request):
            return False
        with use_tool_approval_handler(deny), self.assertRaises(PermissionError):
            await self.service.execute({"action": "create_database", "database": "blocked"})
        self.assertEqual((await self.service.execute({"action": "list_databases"}))["databases"], [])

    async def test_migrations_maintenance_and_bulk_guards(self):
        await self.service.execute({"action": "create_database", "database": "maintenance"})
        await self.service.execute({
            "action": "apply_migration", "database": "maintenance",
            "migration": {"version": 1, "name": "initial"},
            "operations": [{"action": "create_table", "table": "events", "columns": [{"name": "id", "type": "INTEGER"}]}],
        })
        migrations = await self.service.execute({"action": "list_migrations", "database": "maintenance"})
        self.assertEqual(migrations["migrations"][0]["version"], 1)
        self.assertTrue((await self.service.execute({"action": "integrity_check", "database": "maintenance"}))["ok"])
        self.assertTrue((await self.service.execute({"action": "vacuum", "database": "maintenance"}))["vacuumed"])
        with self.assertRaises(ValueError):
            await self.service.execute({"action": "delete", "database": "maintenance", "table": "events"})
        self.assertEqual(self.service.classify_risk({"action": "delete_database", "database": "maintenance"}), "critical")

    async def test_inline_approval_is_consumed_at_execution_and_single_use(self):
        await self.service.execute({"action": "create_database", "database": "once"})
        await self.service.execute({
            "action": "create_table", "database": "once", "table": "items",
            "columns": [{"name": "id", "type": "INTEGER"}],
        })
        calls = []
        original = self.service.approvals.consume_inline
        def consume(request):
            calls.append(request.id)
            original(request)
        self.service.approvals.consume_inline = consume
        async def approve(_request):
            return True
        with use_tool_approval_handler(approve):
            result = await self.service.execute({
                "action": "drop_table", "database": "once", "table": "items",
            })
        self.assertEqual(len(calls), 1)
        with self.assertRaises(PermissionError):
            await self.service.execute({
                "action": "drop_table", "database": "once", "table": "items",
                "approval_id": calls[0],
            })

    async def test_expired_token_cannot_execute(self):
        await self.service.execute({"action": "create_database", "database": "expiry"})
        await self.service.execute({
            "action": "create_table", "database": "expiry", "table": "items",
            "columns": [{"name": "id", "type": "INTEGER"}],
        })
        metadata = self.service.registry.get_database("expiry")
        operation = {"action": "drop_table", "database": "expiry", "table": "items"}
        async def approve(_request):
            return True
        with use_tool_approval_handler(approve):
            token = await self.service.approvals.request(
                "manage_database.drop_table", f"workspace://alice/{metadata['id']}/items",
                {**operation, "database_id": metadata["id"]}, "high", "Drops items.", expires_in=1,
            )
        with self.service.registry.connection() as db:
            db.execute("UPDATE approval_requests SET expires_at=? WHERE id=?", ("2000-01-01T00:00:00+00:00", token["id"]))
        with self.assertRaises(PermissionError):
            await self.service.execute({**operation, "approval_id": token["id"]})
        self.assertEqual(len((await self.service.execute({"action": "list_tables", "database": "expiry"}))["tables"]), 1)

    async def test_identifier_injection_and_traversal_rejected(self):
        await self.service.execute({"action": "create_database", "database": "safe"})
        with self.assertRaises(ValueError):
            await self.service.execute({
                "action": "create_table", "database": "safe", "table": "bad; DROP TABLE x",
                "columns": [{"name": "id", "type": "INTEGER"}],
            })
        with self.assertRaises(ValueError):
            await self.service.execute({"action": "create_database", "database": "../escape"})
        with self.assertRaises(ValueError):
            await self.service.execute({"action": "create_database", "database": "safe"})


if __name__ == "__main__":
    unittest.main()
