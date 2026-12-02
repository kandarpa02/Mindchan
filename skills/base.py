import re
from pathlib import Path
import yaml

SKILLS_DIR = Path(__file__).resolve().parent

SKILL_DICT = {
    "multi-agent": SKILLS_DIR / "multi_agent" / "MULTI_AGENT.md",
    "web-search": SKILLS_DIR / "web_search" / "WEB_SEARCH.md",
    "media-download": SKILLS_DIR / "media_download" / "MEDIA_DOWNLOAD.md",
    "programming_skill": SKILLS_DIR / "programming" / "PROGRAMMING.md",
    "lead-generation": SKILLS_DIR / "lead_generation" / "LEAD_GENERATION.md",
    "ui-unslop": SKILLS_DIR / "ui_unslop" / "UI_UNSLOP.md",
    "bugfix": SKILLS_DIR / "bugfix" / "BUGFIX.md",
}

SKILL_ALIASES = {
    "multi_agent": "multi-agent",
    "web_search": "web-search",
    "media_download": "media-download",
    "programming": "programming_skill",
    "lead_generation": "lead-generation",
    "ui_unslop": "ui-unslop",
}

_FRONTMATTER_PATTERN = re.compile(r"\A---\s*\n(.*?)\n---(?:\s*\n|\Z)", re.DOTALL)


def _read_skill_metadata(name: str) -> tuple[str, str]:
    normalized_name = SKILL_ALIASES.get(name, name)
    path = SKILL_DICT.get(normalized_name)

    if path is None:
        raise ValueError(f"Unknown skill: {name}")

    if not path.is_file():
        raise FileNotFoundError(f"Skill documentation not found: {path}")

    content = path.read_text(encoding="utf-8")
    match = _FRONTMATTER_PATTERN.match(content)

    if match is None:
        raise ValueError(f"Skill metadata is missing: {path}")

    try:
        metadata = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML metadata in {path}: {exc}") from exc

    skill_name = metadata.get("name")
    description = metadata.get("description")

    if not isinstance(skill_name, str) or not skill_name.strip():
        raise ValueError(f"Skill name is missing: {path}")

    if not isinstance(description, str) or not description.strip():
        raise ValueError(f"Skill description is missing: {path}")

    if skill_name != normalized_name:
        raise ValueError(
            f"Skill name mismatch for {path}: "
            f"expected {normalized_name}, found {skill_name}"
        )

    return description.strip(), content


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