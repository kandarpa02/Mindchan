"""Skill discovery, canonicalization, and resource reads."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from skills.base import SKILL_ALIASES, SKILL_DICT, normalize_skill_name

from .archive import MAX_SKILL_FILE_BYTES

SKILL_NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
FRONTMATTER_PATTERN = re.compile(r"\A---\s*\n(.*?)\n---(?:\s*\n|\Z)", re.DOTALL)


@dataclass(frozen=True)
class SkillEntry:
    name: str
    description: str
    path: Path
    source: str

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "aliases": sorted(
                alias for alias, target in SKILL_ALIASES.items() if target == self.name
            ),
            "source": self.source,
        }


def personal_skills_dir() -> Path:
    configured = os.environ.get("MINDCHAN_SKILLS_DIR")
    return (
        Path(configured).expanduser()
        if configured
        else Path.home() / ".mindchan" / "skills"
    )


def parse_skill_document(
    path: Path, expected_name: str | None = None
) -> tuple[str, str, str]:
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Skill documentation not found: {path}")
    if path.stat().st_size > MAX_SKILL_FILE_BYTES:
        raise ValueError(f"SKILL.md exceeds the 2 MB limit: {path}")
    content = path.read_text(encoding="utf-8")
    match = FRONTMATTER_PATTERN.match(content)
    if match is None:
        raise ValueError(f"SKILL.md must start with YAML frontmatter: {path}")
    try:
        metadata = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML metadata in {path}: {exc}") from exc
    if not isinstance(metadata, dict):
        raise ValueError(f"Skill frontmatter must be an object: {path}")

    name = metadata.get("name", expected_name or path.parent.name)
    description = metadata.get("description")
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"Skill name is missing: {path}")
    name = name.strip()
    if not SKILL_NAME_PATTERN.fullmatch(name):
        raise ValueError(
            f"Invalid skill name {name!r}. Use lowercase letters, numbers, and hyphens."
        )
    if expected_name is not None and name != expected_name:
        raise ValueError(
            f"Skill name mismatch for {path}: expected {expected_name}, found {name}"
        )
    if not isinstance(description, str) or not description.strip():
        raise ValueError(f"Skill description is missing: {path}")
    return name, " ".join(description.split()), content


class SkillCatalog:
    """The authoritative view of bundled and personal skills."""

    def __init__(
        self,
        personal_dir: str | Path | None = None,
        builtin: dict[str, Path] | None = None,
    ) -> None:
        self.personal_dir = (
            Path(personal_dir).expanduser()
            if personal_dir is not None
            else personal_skills_dir()
        )
        self.builtin = dict(builtin or SKILL_DICT)

    def paths(self) -> dict[str, Path]:
        paths = {name: path for name, path in self.builtin.items()}
        root = self.personal_dir
        if root.is_symlink() or not root.is_dir():
            return paths
        try:
            entries = sorted(root.iterdir(), key=lambda path: path.name)
        except OSError:
            return paths
        for entry in entries:
            if (
                not SKILL_NAME_PATTERN.fullmatch(entry.name)
                or entry.is_symlink()
                or not entry.is_dir()
            ):
                continue
            try:
                parse_skill_document(entry / "SKILL.md", expected_name=entry.name)
            except (OSError, UnicodeError, ValueError):
                # One malformed personal skill must not hide the others.
                continue
            paths[entry.name] = entry / "SKILL.md"
        return paths

    def entries(self) -> list[SkillEntry]:
        entries = []
        for name, path in self.paths().items():
            try:
                if name in self.builtin:
                    description = _read_builtin_metadata(name)[0]
                    source = "bundled"
                else:
                    _, description, _ = parse_skill_document(
                        path, expected_name=name
                    )
                    source = "personal"
            except (OSError, UnicodeError, ValueError):
                continue
            entries.append(SkillEntry(name, description, path, source))
        return entries

    def canonical(self, name: str) -> str:
        normalized = normalize_skill_name(name)
        paths = self.paths()
        if normalized in paths:
            return normalized
        canonical = SKILL_ALIASES.get(normalized, normalized)
        if canonical in paths:
            return canonical
        matches = [
            candidate
            for candidate in paths
            if candidate.replace("-", "_") == canonical.replace("-", "_")
        ]
        if len(matches) == 1:
            return matches[0]
        raise ValueError(f"Unknown skill: {name}")

    def load(self, name: str) -> str:
        canonical = self.canonical(name)
        if canonical in self.builtin:
            return _read_builtin_metadata(canonical)[1]
        return parse_skill_document(
            self.paths()[canonical], expected_name=canonical
        )[2]

    def root(self, name: str) -> tuple[str, Path]:
        canonical = self.canonical(name)
        if canonical in self.builtin:
            return canonical, self.builtin[canonical].parent
        return canonical, (self.personal_dir / canonical).resolve()

    def read_resource(self, name: str, file_path: str | None = None) -> dict:
        canonical, root = self.root(name)
        if file_path is None:
            return {
                "name": canonical,
                "file": "SKILL.md",
                "content": self.load(canonical),
            }
        relative = Path(file_path)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Skill resource paths must stay inside the skill directory.")
        target = (root / relative).resolve()
        if target != root and root not in target.parents:
            raise ValueError("Skill resource paths must stay inside the skill directory.")
        if not target.is_file() or target.is_symlink():
            raise ValueError(f"Skill resource not found: {file_path}")
        if target.stat().st_size > MAX_SKILL_FILE_BYTES:
            raise ValueError(f"Skill resource exceeds the 2 MB limit: {file_path}")
        try:
            content = target.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(
                f"Skill resource is not UTF-8 text: {file_path}"
            ) from exc
        return {"name": canonical, "file": relative.as_posix(), "content": content}

    def format(self) -> str:
        return "\n".join(
            f"- {entry.name}: {entry.description}" for entry in self.entries()
        )


def _read_builtin_metadata(name: str) -> tuple[str, str]:
    from skills.base import _read_skill_metadata

    return _read_skill_metadata(name)


def skill_paths() -> dict[str, Path]:
    return SkillCatalog().paths()


def canonical_skill_name(name: str) -> str:
    return SkillCatalog().canonical(name)


def list_skills() -> list[dict]:
    return [entry.as_dict() for entry in SkillCatalog().entries()]


def format_skill_catalog() -> str:
    return SkillCatalog().format()


def load_skill(name: str) -> str:
    return SkillCatalog().load(name)


def read_skill_resource(name: str, file_path: str | None = None) -> dict:
    return SkillCatalog().read_resource(name, file_path)


__all__ = [
    "SkillCatalog",
    "SkillEntry",
    "canonical_skill_name",
    "format_skill_catalog",
    "list_skills",
    "load_skill",
    "parse_skill_document",
    "personal_skills_dir",
    "read_skill_resource",
    "skill_paths",
]
