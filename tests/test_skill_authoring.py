import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mindchan.skills import (
    SkillManager,
    build_skill_manage_tool,
    create_skill,
    list_revisions,
    load_skill,
    patch_skill,
    read_skill_resource,
    write_resource,
)


class SkillAuthoringTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "skills"
        self.environment = patch.dict(
            "os.environ", {"MINDCHAN_SKILLS_DIR": str(self.root)}
        )
        self.environment.start()

    def tearDown(self):
        self.environment.stop()
        self.temp.cleanup()

    def test_create_patch_and_revision_history(self):
        created = create_skill(
            self.root,
            "release-check",
            "Check releases: before publishing.",
            "# Release check\n\nRun the tests.",
        )
        self.assertTrue(created["created"])
        self.assertIn("Run the tests", load_skill("release-check"))
        skill = next(
            item for item in SkillManager().list() if item["name"] == "release-check"
        )
        self.assertEqual(skill["source"], "personal")

        patch_skill(
            self.root,
            "release-check",
            "Run the tests.",
            "Run the full test suite.",
            reason="clarify verification",
        )
        self.assertIn("Run the full test suite", load_skill("release-check"))
        revisions = list_revisions(self.root, "release-check")
        self.assertEqual(len(revisions), 1)
        self.assertEqual(revisions[0]["reason"], "clarify verification")

    def test_patch_requires_a_single_match(self):
        create_skill(self.root, "release-check", "Check releases.", "one two two")
        with self.assertRaisesRegex(ValueError, "exactly one match"):
            patch_skill(self.root, "release-check", "two", "three")

    def test_create_refuses_overwrite_without_flag(self):
        create_skill(self.root, "release-check", "Check releases.", "body")
        with self.assertRaisesRegex(ValueError, "already exists"):
            create_skill(self.root, "release-check", "Check releases.", "new body")
        create_skill(
            self.root, "release-check", "Check releases.", "new body", overwrite=True
        )
        self.assertIn("new body", load_skill("release-check"))
        self.assertEqual(len(list_revisions(self.root, "release-check")), 1)

    def test_companion_resources_and_traversal_rejection(self):
        create_skill(self.root, "release-check", "Check releases.", "# Index")
        write_resource(
            self.root, "release-check", "references/guide.md", "# Guide\n\nDetails."
        )
        resource = read_skill_resource("release-check", "references/guide.md")
        self.assertEqual(resource["file"], "references/guide.md")
        self.assertIn("Details.", resource["content"])
        with self.assertRaisesRegex(ValueError, "inside the skill directory"):
            read_skill_resource("release-check", "../escape.md")

    def test_bundled_skills_are_read_only(self):
        with self.assertRaisesRegex(ValueError, "bundled and read-only"):
            create_skill(self.root, "web-search", "Override", "body")
        with self.assertRaisesRegex(ValueError, "bundled and read-only"):
            patch_skill(self.root, "web-search", "a", "b")

    async def test_skill_manage_tool_actions(self):
        tool = build_skill_manage_tool()
        created = json.loads(await tool.on_invoke_tool(None, json.dumps({
            "action": "create",
            "name": "release-check",
            "description": "Check releases.",
            "instructions": "# Steps\n\nRun tests.",
        }, ensure_ascii=False)))
        self.assertTrue(created["created"])
        viewed = json.loads(await tool.on_invoke_tool(None, '{"action":"view","name":"release-check"}'))
        self.assertIn("Run tests", viewed["instructions"])
        listed = json.loads(await tool.on_invoke_tool(None, '{"action":"list"}'))
        self.assertIn("release-check", {item["name"] for item in listed["skills"]})
        removed = json.loads(await tool.on_invoke_tool(None, '{"action":"delete","name":"release-check"}'))
        self.assertTrue(removed["removed"])


if __name__ == "__main__":
    unittest.main()
