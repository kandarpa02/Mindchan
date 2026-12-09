import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mindchan.agents.workflow import MindchanClient
from mindchan.tools.approval import use_medium_risk_policy
from mindchan.workspace.service import WorkspaceDatabaseService
from mindchan.workspace.tools import build_manage_database_tool
from mindchan.approvals.tools import build_request_approval_tool


class WorkspaceToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_agent_exposes_exactly_two_new_tools(self):
        with tempfile.TemporaryDirectory() as temp, patch(
            "mindchan.agents.workflow.WORKSPACE", Path(temp)
        ):
            client = MindchanClient("https://example.test/v1", "key")
            agent = client.create_agent("test-model", user_id="alice")
            names = [tool.name for tool in agent.tools]
        self.assertEqual(names.count("manage_database"), 1)
        self.assertEqual(names.count("request_approval"), 1)

    async def test_tool_schema_and_preapproval(self):
        with tempfile.TemporaryDirectory() as temp:
            service = WorkspaceDatabaseService("alice", Path(temp))
            database_tool = build_manage_database_tool(service)
            approval_tool = build_request_approval_tool(service)
            with use_medium_risk_policy("auto"):
                await database_tool.on_invoke_tool(None, json.dumps({
                    "action": "create_database", "database": "notes"
                }))
                await database_tool.on_invoke_tool(None, json.dumps({
                    "action": "create_table", "database": "notes", "table": "items",
                    "columns": [{"name": "id", "type": "INTEGER", "primary_key": True}],
                }))
            metadata = service.registry.get_database("notes")
            parameters = {
                "action": "drop_table", "database": "notes", "table": "items",
                "match": "all", "offset": 0, "all_rows": False, "if_not_exists": False,
                "database_id": metadata["id"],
            }
            async def approve(_request):
                return True
            from mindchan.tools.approval import use_tool_approval_handler
            with use_tool_approval_handler(approve):
                token_result = json.loads(await approval_tool.on_invoke_tool(None, json.dumps({
                    "operation": "manage_database.drop_table",
                    "target": f"workspace://alice/{metadata['id']}/items",
                    "parameters": parameters,
                    "risk": "high",
                    "impact": "Drop items and retain a backup.",
                })))
                self.assertTrue(token_result["approved"])
                result = json.loads(await database_tool.on_invoke_tool(None, json.dumps({
                    **{key: value for key, value in parameters.items() if key != "database_id"},
                    "approval_id": token_result["id"],
                })))
            self.assertTrue(result["dropped"])

            failure = json.loads(await database_tool.on_invoke_tool(None, json.dumps({
                "action": "create_database", "database": "x", "path": "../outside"
            })))
            self.assertIn("could not validate input against its schema", failure)


if __name__ == "__main__":
    unittest.main()
