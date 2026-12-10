import io
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from mindchan.skills import (
    GitSource,
    SkillManager,
    SourceResolutionError,
)
from mindchan.skills.archive import SourceError, extract_archive


DOCUMENT = """---
name: release-check
description: Check releases before publishing.
---

# Release check

1. Run the tests.
"""


def _write_zip(path: Path, members: dict[str, str]) -> None:
    with zipfile.ZipFile(path, "w") as zipped:
        for name, content in members.items():
            zipped.writestr(name, content)


class SourceResolutionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.personal = self.root / "personal"
        self.environment = patch.dict(
            "os.environ", {"MINDCHAN_SKILLS_DIR": str(self.personal)}
        )
        self.environment.start()

    def tearDown(self):
        self.environment.stop()
        self.temp.cleanup()

    async def test_local_source_is_reported_and_installed(self):
        source = self.root / "release-check"
        source.mkdir()
        (source / "SKILL.md").write_text(DOCUMENT, encoding="utf-8")
        manager = SkillManager()
        self.assertTrue(manager.inspect(str(source))["strategies"][0]["supports"])
        result = await manager.install(str(source))
        self.assertEqual(result["strategy"], "local")
        self.assertEqual(result["name"], "release-check")

    async def test_direct_https_document(self):
        def fake_download(_url, path):
            Path(path).write_text(DOCUMENT, encoding="utf-8")

        with patch("mindchan.skills.sources.remote.download", fake_download):
            result = await SkillManager().install(
                "https://example.test/skills/release-check/SKILL.md"
            )
        self.assertEqual(result["strategy"], "http")
        self.assertTrue((self.personal / "release-check" / "SKILL.md").is_file())

    async def test_github_tree_subdirectory(self):
        archive = self.root / "repo.zip"
        _write_zip(archive, {
            "repo-main/skills/release-check/SKILL.md": DOCUMENT,
            "repo-main/skills/release-check/references/guide.md": "guide",
        })

        def fake_download(_url, path):
            __import__("shutil").copyfile(archive, path)

        with patch("mindchan.skills.sources.github.download", fake_download):
            result = await SkillManager().install(
                "https://github.com/example/repo/tree/main/skills/release-check"
            )
        self.assertEqual(result["strategy"], "github")
        self.assertTrue(
            (self.personal / "release-check" / "references" / "guide.md").is_file()
        )

    async def test_github_blob_document(self):
        def fake_download(_url, path):
            Path(path).write_text(DOCUMENT, encoding="utf-8")

        with patch("mindchan.skills.sources.github.download", fake_download):
            result = await SkillManager().install(
                "https://github.com/example/repo/blob/main/skills/release-check/SKILL.md"
            )
        self.assertEqual(result["strategy"], "github")
        self.assertEqual(result["name"], "release-check")

    async def test_unsupported_reference_reports_guidance(self):
        manager = SkillManager()
        with self.assertRaises(SourceResolutionError) as raised:
            await manager.install("ftp://example.test/skill")
        self.assertIn("Could not acquire a skill", str(raised.exception))
        self.assertIn("GitHub repository", str(raised.exception))

    def test_git_source_reference_parsing(self):
        source = GitSource()
        self.assertTrue(source.supports("https://example.test/team/skill.git"))
        self.assertTrue(source.supports("git+https://example.test/team/skill"))
        self.assertTrue(source.supports("git@example.test:team/skill.git"))
        self.assertTrue(source.supports("ssh://git@example.test/team/skill.git"))
        self.assertEqual(
            source._split_reference("git+https://example.test/team/skill@v2"),
            ("https://example.test/team/skill", "v2"),
        )
        self.assertEqual(
            source._split_reference("https://example.test/team/skill@feature/x"),
            ("https://example.test/team/skill", "feature/x"),
        )
        self.assertEqual(
            source._split_reference("ssh://git@example.test/team/skill.git"),
            ("ssh://git@example.test/team/skill.git", None),
        )
        self.assertEqual(
            source._split_reference("git@example.test:team/skill.git@v2"),
            ("git@example.test:team/skill.git", "v2"),
        )

    async def test_explicit_source_type_must_recognize_reference(self):
        with self.assertRaisesRegex(ValueError, "does not recognize"):
            await SkillManager().install("/tmp/skill", source_type="github")

    def test_tar_archive_rejects_traversal(self):
        archive = self.root / "bad.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            data = b"escape"
            info = tarfile.TarInfo("../escape.txt")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        with self.assertRaisesRegex(SourceError, "unsafe path"):
            extract_archive(archive, self.root / "out")
        self.assertFalse((self.root / "escape.txt").exists())

    def test_inspect_lists_every_strategy(self):
        report = SkillManager().inspect("https://github.com/example/repo")
        strategies = {entry["strategy"]: entry["supports"] for entry in report["strategies"]}
        self.assertTrue(strategies["github"])
        self.assertTrue(strategies["http"])
        self.assertFalse(strategies["local"])


if __name__ == "__main__":
    unittest.main()
