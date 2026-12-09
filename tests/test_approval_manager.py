import asyncio
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from mindchan.approvals.manager import ApprovalManager, ApprovalRequest, iso_time, utc_now
from mindchan.tools.approval import (
    use_medium_risk_policy,
    use_tool_approval_handler,
    use_tool_permission_mode,
)
from mindchan.workspace.paths import database_root
from mindchan.workspace.registry import WorkspaceRegistry


class ApprovalManagerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.registry = WorkspaceRegistry(Path(self.temp.name), "alice", "workspace")
        self.manager = ApprovalManager(self.registry, "alice", timeout=1)

    async def asyncTearDown(self):
        self.temp.cleanup()

    async def test_high_risk_fails_closed_in_auto_mode(self):
        with self.assertRaises(PermissionError):
            await self.manager.ensure("drop", "db", {"x": 1}, "high", "Data loss")

    async def test_medium_policy_is_configurable(self):
        with use_medium_risk_policy("auto"):
            self.assertIsNone(await self.manager.ensure("write", "db", {}, "medium", "Writes"))
        with use_medium_risk_policy("manual"):
            with self.assertRaises(PermissionError):
                await self.manager.ensure("write", "db", {}, "medium", "Writes")

    async def test_manual_mode_still_applies_to_low_risk(self):
        async def approve(request):
            self.assertEqual(request.risk, "low")
            return True
        with use_tool_permission_mode("manual"), use_tool_approval_handler(approve):
            request = await self.manager.ensure("read", "db", {}, "low", "Reads")
        self.assertIsNotNone(request)

    async def test_expiry_rejection_cancellation_and_audit(self):
        async def approve(_request):
            return True
        with use_tool_approval_handler(approve):
            approved = await self.manager.request("drop", "db", {"x": 1}, "high", "Drops")
        first_request = ApprovalRequest(**{
            key: value for key, value in approved.items() if key in ApprovalRequest.__dataclass_fields__
        })
        self.manager.consume(first_request)
        with self.assertRaises(PermissionError):
            self.manager.consume(first_request)
        # Bind a fresh approved token, then alter parameters.
        with use_tool_approval_handler(approve):
            approved = await self.manager.request("drop", "db", {"x": 1}, "high", "Drops")
        request = ApprovalRequest(**{
            key: value for key, value in approved.items() if key in ApprovalRequest.__dataclass_fields__
        })
        with self.assertRaises(PermissionError):
            self.manager.consume(ApprovalRequest(**{**request.as_dict(), "parameters_hash": "bad"}))

        async def deny(_request):
            return False
        with use_tool_approval_handler(deny):
            denied = await self.manager.request("drop", "db", {}, "high", "Drops")
        self.assertFalse(denied["approved"])

        async def wait(_request):
            await asyncio.sleep(5)
            return True
        with use_tool_approval_handler(wait):
            expired = await self.manager.request("drop", "db", {}, "high", "Drops", expires_in=1)
        self.assertFalse(expired["approved"])
        outcomes = {row["outcome"] for row in self.registry.audit_history()}
        self.assertTrue({"rejected_token", "denied", "expired"}.issubset(outcomes))

    async def test_cancelled_request_is_audited(self):
        async def wait(_request):
            await asyncio.sleep(30)
            return True
        with use_tool_approval_handler(wait):
            task = asyncio.create_task(self.manager.request("drop", "db", {}, "high", "Drops"))
            await asyncio.sleep(0.05)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertIn("cancelled", {row["outcome"] for row in self.registry.audit_history()})


if __name__ == "__main__":
    unittest.main()
