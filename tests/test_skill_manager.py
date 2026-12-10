import asyncio
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from agents import OpenAIChatCompletionsModel

from mindchan.agents.workflow import MindchanClient
from mindchan.skills import (
    SkillManager,
    canonical_skill_name,
    list_skills,
    load_skill,
)


DOCUMENT = """---
name: release-check
description: Check releases before publishing. Use when asked to verify a release.
---

# Release check

1. Run the tests.
2. Inspect the package contents.
"""


class SkillManagerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.personal = self.root / "personal"
        self.environment = patch.dict("os.environ", {"MINDCHAN_SKILLS_DIR": str(self.personal)})
        self.environment.start()

    def tearDown(self):
        self.environment.stop()
        self.temp.cleanup()

    def make_source(self, name="release-check"):
        source = self.root / f"source-{name}"
        source.mkdir(exist_ok=True)
        (source / "SKILL.md").write_text(DOCUMENT.replace("release-check", name), encoding="utf-8")
        (source / "reference.txt").write_text("release notes", encoding="utf-8")
        (source / ".git").mkdir()
        (source / ".git" / "secret").write_text("do not copy", encoding="utf-8")
        return source

    async def test_install_discovers_and_loads_skill_next_turn(self):
        manager = SkillManager()
        result = await manager.install(str(self.make_source()))
        self.assertTrue(result["installed"])
        self.assertEqual(result["name"], "release-check")
        self.assertTrue((self.personal / "release-check" / "reference.txt").is_file())
        self.assertFalse((self.personal / "release-check" / ".git").exists())
        self.assertEqual(canonical_skill_name("release_check"), "release-check")
        self.assertIn("Run the tests", load_skill("release-check"))
        installed = next(skill for skill in list_skills() if skill["name"] == "release-check")
        self.assertEqual(installed["source"], "personal")

        client = MindchanClient(api_key="key")
        agent = client.create_agent(OpenAIChatCompletionsModel(model="model", openai_client=client.client))
        self.assertIn("manage_skills", {tool.name for tool in agent.tools})
        self.assertIn("skill_manage", {tool.name for tool in agent.tools})
        self.assertIn("delegate_task", {tool.name for tool in agent.tools})
        refreshed = await agent.get_system_prompt(None)
        self.assertIn("release-check", refreshed)

        await manager.install(str(self.make_source("second-skill")))
        refreshed = await agent.get_system_prompt(None)
        self.assertIn("second-skill", refreshed)
        await client.aclose()

    async def test_duplicate_and_failed_replacement_preserve_existing_skill(self):
        source = self.make_source()
        await SkillManager().install(str(source))
        with self.assertRaisesRegex(ValueError, "already exists"):
            await SkillManager().install(str(source))

        source.joinpath("SKILL.md").write_text("not frontmatter", encoding="utf-8")
        with self.assertRaises(ValueError):
            await SkillManager().install(str(source), overwrite=True)
        self.assertIn("Run the tests", load_skill("release-check"))

    async def test_remove_only_personal_skill(self):
        manager = SkillManager()
        await manager.install(str(self.make_source()))
        self.assertTrue(await manager.remove("release-check"))
        self.assertFalse(self.personal.joinpath("release-check").exists())
        self.assertFalse(await manager.remove("release-check"))
        with self.assertRaisesRegex(ValueError, "Bundled"):
            await manager.remove("web-search")

    async def test_zip_url_installs_one_nested_skill(self):
        archive = self.root / "repo.zip"
        with zipfile.ZipFile(archive, "w") as zipped:
            zipped.writestr("repo-main/release-check/SKILL.md", DOCUMENT)
            zipped.writestr("repo-main/release-check/reference.txt", "release notes")
        def copy_archive(_url, path):
            __import__("shutil").copyfile(archive, path)

        with patch("mindchan.skills.sources.github.download", copy_archive):
            result = await SkillManager().install("https://github.com/example/repo")
        self.assertEqual(result["name"], "release-check")
        self.assertEqual(result["strategy"], "github")
        self.assertTrue((self.personal / "release-check" / "reference.txt").is_file())

    async def test_rejects_path_traversal_archive(self):
        from mindchan.skills.archive import SourceError, extract_archive

        archive = self.root / "bad.zip"
        with zipfile.ZipFile(archive, "w") as zipped:
            zipped.writestr("../escape.txt", "bad")
        with self.assertRaisesRegex(SourceError, "unsafe path"):
            extract_archive(archive, self.root / "out")
        self.assertFalse((self.root / "escape.txt").exists())

    def test_malformed_personal_skill_does_not_hide_builtins(self):
        self.personal.mkdir()
        (self.personal / "broken").mkdir()
        (self.personal / "broken" / "SKILL.md").write_text("not frontmatter", encoding="utf-8")
        self.assertIn("web-search", {skill["name"] for skill in list_skills()})
        self.assertIn("Web Search", load_skill("web-search"))

    def test_multiple_skills_require_explicit_subdirectory(self):
        from mindchan.skills.installer import SkillInstaller

        source = self.root / "repo"
        (source / "one").mkdir(parents=True)
        (source / "two").mkdir()
        (source / "one" / "SKILL.md").write_text(DOCUMENT, encoding="utf-8")
        (source / "two" / "SKILL.md").write_text(DOCUMENT, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Multiple"):
            SkillInstaller.find_document(source)

    async def test_manage_tool_install_list_and_remove(self):
        from mindchan.skills import build_manage_skills_tool

        tool = build_manage_skills_tool()
        installed = json.loads(await tool.on_invoke_tool(None, json.dumps({
            "action": "install", "source": str(self.make_source()),
        })))
        self.assertTrue(installed["installed"])
        listed = json.loads(await tool.on_invoke_tool(None, '{"action":"list"}'))
        self.assertIn("release-check", {skill["name"] for skill in listed["skills"]})
        removed = json.loads(await tool.on_invoke_tool(None, '{"action":"remove","name":"release-check"}'))
        self.assertTrue(removed["removed"])


if __name__ == "__main__":
    unittest.main()
