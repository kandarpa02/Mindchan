import re
from pathlib import Path

SKILLS_DIR = Path(__file__).resolve().parent

SKILL_DICT = {
    "multi_agent": SKILLS_DIR / "multi_agent" / "MULTI_AGENT.md",
    "web_search": SKILLS_DIR / "web_search" / "WEB_SEARCH.md",
    "media_download": SKILLS_DIR / "media_download" / "MEDIA_DOWNLOAD.md",
    "programming": SKILLS_DIR / "programming" / "PROGRAMMING.md",
    "lead_generation": SKILLS_DIR / "lead_generation" / "LEAD_GENERATION.md",
    "ui_unslop": SKILLS_DIR / "ui_unslop" / "UI_UNSLOP.md",
    "bugfix": SKILLS_DIR / "bugfix" / "BUGFIX.md"
}

_FRONTMATTER_PATTERN = re.compile(r"\A---\s*\n(.*?)\n---(?:\s*\n|\Z)", re.DOTALL)


def _read_skill_metadata(name: str) -> tuple[str, str]:
    path = SKILL_DICT.get(name)

    if path is None:
        raise ValueError(f"Unknown skill: {name}")

    if not path.is_file():
        raise FileNotFoundError(
            f"Skill documentation not found: {path}"
        )

    content = path.read_text(encoding="utf-8")
    match = _FRONTMATTER_PATTERN.match(content)
    if match is None:
        raise ValueError(f"Skill metadata is missing: {path}")

    metadata = {}
    for line in match.group(1).splitlines():
        key, separator, value = line.partition(":")
        if separator and key.strip() in {"name", "description"}:
            metadata[key.strip()] = value.strip().strip("\"'")

    skill_name = metadata.get("name")
    description = metadata.get("description")
    if not skill_name or not description:
        raise ValueError(f"Skill name or description is missing: {path}")
    if skill_name != name:
        raise ValueError(
            f"Skill name mismatch for {path}: expected {name}, found {skill_name}"
        )

    return description, content


def list_skills() -> list[dict[str, str]]:
    skills = []
    for name in SKILL_DICT:
        description, _ = _read_skill_metadata(name)
        skills.append({"name": name, "description": description})
    return skills


def format_skill_catalog() -> str:
    return "\n".join(
        f"- {skill['name']}: {skill['description']}"
        for skill in list_skills()
    )


def load_skill(name: str) -> str:
    _, content = _read_skill_metadata(name)
    return content