import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from orbit_agent.tools.web.browser_service import BrowserSession
from orbit_agent.tools.web.schemas import BrowserArgs
from orbit_agent.tools.web.security import validate_browser_url


class BrowserUrlValidationTests(unittest.IsolatedAsyncioTestCase):
    async def test_allows_existing_workspace_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir)
            page = workspace / "preview page.html"
            page.write_text("<html></html>", encoding="utf-8")

            self.assertEqual(
                await validate_browser_url(page.as_uri(), workspace),
                page.as_uri(),
            )

    async def test_rejects_file_outside_workspace(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            workspace = root / "workspace"
            workspace.mkdir()
            outside_file = root / "private.html"
            outside_file.write_text("<html></html>", encoding="utf-8")

            with self.assertRaisesRegex(PermissionError, "workspace"):
                await validate_browser_url(outside_file.as_uri(), workspace)

    async def test_uses_public_url_validation_for_http(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            url = "https://example.com"
            with patch(
                "orbit_agent.tools.web.security.validate_public_url",
                new=AsyncMock(return_value=url),
            ) as validate_public_url:
                self.assertEqual(
                    await validate_browser_url(url, Path(temp_dir)),
                    url,
                )
                validate_public_url.assert_awaited_once_with(url)

    async def test_navigation_validation_errors_do_not_escape_tool(self):
        session = BrowserSession()

        with tempfile.TemporaryDirectory() as temp_dir:
            page = Path(temp_dir) / "outside.html"
            page.write_text("<html></html>", encoding="utf-8")
            result = await session.run(
                BrowserArgs(action="navigate", url=page.as_uri())
            )

        self.assertIn("Browser error: PermissionError:", result)
