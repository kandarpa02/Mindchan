"""Built-in skill registry; personal skills are discovered by mindchan.skills."""

from pathlib import Path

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

import re
import yaml

_FRONTMATTER_PATTERN = re.compile(r"\A---\s*\n(.*?)\n---(?:\s*\n|\Z)", re.DOTALL)


def normalize_skill_name(name: str) -> str:
    return re.sub(r"[\s_]+", "-", name.strip().lower())


def _read_skill_metadata(name: str) -> tuple[str, str]:
    path = SKILL_DICT[name]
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
    if skill_name != name:
        raise ValueError(f"Skill name mismatch for {path}: expected {name}, found {skill_name}")
    return description.strip(), content


def canonical_skill_name(name: str) -> str:
    from mindchan.skills import canonical_skill_name as discover

    return discover(name)


def list_skills() -> list[dict]:
    from mindchan.skills import list_skills as discover

    return discover()


def format_skill_catalog() -> str:
    from mindchan.skills import format_skill_catalog as discover

    return discover()


def load_skill(name: str) -> str:
    from mindchan.skills import load_skill as discover

    return discover(name)
