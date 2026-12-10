import unittest

from skills.base import (
    canonical_skill_name,
    format_skill_catalog,
    list_skills,
    load_skill,
)
from mindchan.prompts.base import load_agent_instructions
from mindchan.agents.skill_picker import LoadSkillInput, _load_skill


class SkillLoadingTests(unittest.IsolatedAsyncioTestCase):
    def test_catalog_lists_skill_description(self):
        catalog = format_skill_catalog()

        self.assertIn(
            "- web-search: Search the web, investigate topics",
            catalog,
        )
        self.assertIn("- media-download: Download user-authorized audio or video", catalog)
        self.assertIn(
            "- programming_skill: Use for software engineering tasks in the configured workspace",
            catalog,
        )

    def test_load_skill_returns_full_document(self):
        content = load_skill("web-search")

        self.assertIn("# Web Search", content)
        self.assertIn("## Workflow", content)

    def test_media_download_skill_covers_ffmpeg_merging(self):
        content = load_skill("media-download")

        self.assertIn("imageio_ffmpeg.get_ffmpeg_exe()", content)
        self.assertIn("bestvideo+bestaudio/best", content)
        self.assertIn('"noplaylist": True', content)
        self.assertIn('"outtmpl": "%(id)s.%(ext)s"', content)
        self.assertIn('"noprogress": True', content)

    def test_programming_skill_covers_editing_and_verification(self):
        content = load_skill("programming_skill")

        self.assertIn("Read before you edit", content)
        self.assertIn("the configured workspace", content)
        self.assertIn("`write_file`", content)
        self.assertIn("Do not use the terminal to create, edit, or delete project files", content)
        self.assertIn("Follow existing project conventions", content)
        self.assertIn("run the affected tests", content)
        self.assertIn("Do not claim visual verification", content)
        self.assertNotIn("Code mode", content)

    def test_agent_prompt_includes_catalog_and_on_demand_guidance(self):
        instructions = load_agent_instructions()

        self.assertIn("- web-search:", instructions)
        self.assertIn("load_skill", instructions)
        self.assertIn("run_python_task", instructions)
        normalized_instructions = " ".join(instructions.replace("—", " ").split())
        self.assertIn("python_tasks/download.jpg", normalized_instructions)
        self.assertIn("do not make duplicate filesystem or shell checks", normalized_instructions)
        self.assertIn(
            "Never use `shell` or `run_python_task` as a substitute",
            normalized_instructions,
        )
        self.assertIn(
            'Resolve "it" to the single file or directory Mindchan most recently created',
            normalized_instructions,
        )
        self.assertIn(
            "inspect the error detail. If it is about invalid JSON, a schema validation mismatch, or a known remote error, fix the inputs or code as indicated and retry do not repeat the identical call",
            normalized_instructions,
        )
        self.assertIn(
            "clearly state what failed and stop",
            normalized_instructions,
        )
        self.assertIn(
            "do not load a skill for every request",
            normalized_instructions,
        )
        self.assertIn("mindchan mcp add example_package -- npx -y -p example_package-3d example_package-mcp", instructions)
        self.assertIn("~/.mindchan/mcp.json", instructions)
        self.assertIn('"mcpServers"', instructions)
        self.assertIn("next model turn without restarting the dashboard", instructions)

    def test_skill_aliases_are_canonicalized_and_listed(self):
        self.assertEqual(canonical_skill_name("ui_unslop"), "ui-unslop")
        self.assertEqual(canonical_skill_name("UI Unslop"), "ui-unslop")
        self.assertEqual(canonical_skill_name("programming"), "programming_skill")
        self.assertIn("# UI Unslop", load_skill("ui_unslop"))
        ui_skill = next(skill for skill in list_skills() if skill["name"] == "ui-unslop")
        self.assertEqual(ui_skill["aliases"], ["ui_unslop"])

    def test_unknown_skill_raises(self):
        with self.assertRaisesRegex(ValueError, "Unknown skill"):
            load_skill("missing-skill")

    async def test_load_skill_tool_returns_instructions(self):
        result = await _load_skill(LoadSkillInput(name="web-search"))

        self.assertEqual(result["name"], "web-search")
        self.assertIn("# Web Search", result["instructions"])

    async def test_load_skill_tool_returns_programming_skill(self):
        result = await _load_skill(LoadSkillInput(name="programming_skill"))

        self.assertEqual(result["name"], "programming_skill")
        self.assertIn("# Programming Skill", result["instructions"])


if __name__ == "__main__":
    unittest.main()
