"""Validation and atomic installation of staged skill directories."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from skills.base import SKILL_DICT, normalize_skill_name

from .catalog import SKILL_NAME_PATTERN, SkillCatalog, parse_skill_document

IGNORED_DIRECTORIES = {
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    "node_modules",
    ".mindchan",
    ".revisions",
}


class SkillInstaller:
    """Copy a validated skill directory into the personal catalog atomically."""

    def __init__(
        self,
        skills_dir: str | Path | None = None,
        catalog: SkillCatalog | None = None,
    ) -> None:
        self.catalog = catalog or SkillCatalog()
        self.skills_dir = (
            Path(skills_dir).expanduser() if skills_dir else self.catalog.personal_dir
        )

    def install(
        self,
        source: Path,
        *,
        name: str | None = None,
        overwrite: bool = False,
        source_label: str = "",
        strategy: str = "local",
    ) -> dict:
        source = Path(source).resolve()
        document = self.find_document(source)
        skill_dir = document.parent.resolve()
        resolved_name, description, _ = parse_skill_document(document)
        if name and normalize_skill_name(name) != resolved_name:
            raise ValueError(
                f"Requested name {name!r} conflicts with skill name {resolved_name!r}."
            )
        if resolved_name in SKILL_DICT:
            raise ValueError(f"A bundled skill named {resolved_name!r} already exists.")
        if self.skills_dir.exists() and (
            self.skills_dir.is_symlink() or not self.skills_dir.is_dir()
        ):
            raise ValueError("The personal skills location is not a real directory.")

        destination = self.skills_dir / resolved_name
        try:
            if skill_dir == destination.resolve():
                raise ValueError("Skill source is the installation directory itself.")
            if destination.resolve() in skill_dir.parents:
                raise ValueError("Skill source cannot contain the installation directory.")
        except OSError:
            pass
        if destination.exists() and not overwrite:
            raise ValueError(
                f"Skill {resolved_name!r} already exists. Set overwrite=true to replace it."
            )
        if destination.is_symlink():
            raise ValueError("Refusing to replace a symlinked skill directory.")

        self.skills_dir.mkdir(parents=True, exist_ok=True)
        staging = self.skills_dir / f".{resolved_name}.installing-{uuid.uuid4().hex}"
        backup = self.skills_dir / f".{resolved_name}.backup-{uuid.uuid4().hex}"
        try:
            shutil.copytree(
                skill_dir,
                staging,
                ignore=self._ignore_source,
                symlinks=True,
                ignore_dangling_symlinks=True,
            )
            parse_skill_document(staging / "SKILL.md", expected_name=resolved_name)
            if destination.exists():
                destination.rename(backup)
            staging.rename(destination)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            if backup.exists() and not destination.exists():
                backup.rename(destination)
            raise
        shutil.rmtree(backup, ignore_errors=True)
        return {
            "name": resolved_name,
            "description": description,
            "path": str(destination / "SKILL.md"),
            "directory": str(destination),
            "source": source_label,
            "strategy": strategy,
            "installed": True,
            "message": (
                "Skill installed. It is available through load_skill in the next "
                "model turn."
            ),
        }

    def remove(self, name: str) -> bool:
        canonical = normalize_skill_name(name)
        if not SKILL_NAME_PATTERN.fullmatch(canonical):
            raise ValueError(f"Unknown skill: {name}")
        if canonical in SKILL_DICT:
            raise ValueError("Bundled skills cannot be removed.")
        destination = self.skills_dir / canonical
        if destination.is_symlink() or not destination.is_dir():
            return False
        shutil.rmtree(destination)
        revisions = self.skills_dir / ".revisions" / canonical
        if revisions.is_dir() and not revisions.is_symlink():
            shutil.rmtree(revisions, ignore_errors=True)
        return True

    @staticmethod
    def find_document(source: Path) -> Path:
        if source.is_file() and source.name == "SKILL.md":
            return source
        if not source.is_dir():
            raise ValueError(f"Skill source does not exist: {source}")
        direct = source / "SKILL.md"
        if direct.is_file():
            return direct
        candidates = []
        for candidate in source.rglob("SKILL.md"):
            relative = candidate.relative_to(source)
            if any(part in IGNORED_DIRECTORIES for part in relative.parts):
                continue
            if candidate.is_symlink():
                continue
            candidates.append(candidate)
        if len(candidates) == 1:
            return candidates[0]
        if not candidates:
            raise ValueError(
                "No SKILL.md found. Provide a skill directory or a repository "
                "containing exactly one skill."
            )
        names = ", ".join(
            str(candidate.relative_to(source)) for candidate in candidates[:8]
        )
        raise ValueError(
            f"Multiple SKILL.md files found ({names}). Provide the path to one "
            "skill directory."
        )

    @staticmethod
    def _ignore_source(_directory: str, names: list[str]) -> set[str]:
        return {name for name in names if name in IGNORED_DIRECTORIES}
