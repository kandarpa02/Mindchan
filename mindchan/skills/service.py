"""Application-facing skill operations."""

from __future__ import annotations

import asyncio
from pathlib import Path

from .catalog import SkillCatalog, personal_skills_dir
from .installer import SkillInstaller
from .sources import (
    DEFAULT_SOURCES,
    SkillSource,
    SourceResolutionError,
    describe_sources,
)


class SkillManager:
    """Resolve a source, install it atomically, and expose the catalog."""

    def __init__(
        self,
        skills_dir: str | Path | None = None,
        sources: list[SkillSource] | None = None,
    ) -> None:
        root = Path(skills_dir).expanduser() if skills_dir else personal_skills_dir()
        self.catalog = SkillCatalog(personal_dir=root)
        self.installer = SkillInstaller(root, self.catalog)
        self.sources = list(sources if sources is not None else DEFAULT_SOURCES)

    @property
    def skills_dir(self) -> Path:
        return self.installer.skills_dir

    def list(self) -> list[dict]:
        return [entry.as_dict() for entry in self.catalog.entries()]

    def view(self, name: str, file_path: str | None = None) -> dict:
        return self.catalog.read_resource(name, file_path)

    def inspect(self, reference: str) -> dict:
        """Report which acquisition strategies claim a reference."""

        return {
            "reference": reference,
            "strategies": describe_sources(self.sources, reference),
        }

    async def install(
        self,
        source: str,
        *,
        name: str | None = None,
        overwrite: bool = False,
        source_type: str | None = None,
    ) -> dict:
        reference = source.strip()
        if not reference:
            raise ValueError(
                "Provide a local skill directory, an HTTPS SKILL.md or archive "
                "URL, a GitHub repository/tree URL, or a Git repository URL."
            )

        candidates = self.sources
        if source_type and source_type != "auto":
            available = {item.name: item for item in self.sources}
            try:
                candidates = [available[source_type]]
            except KeyError as exc:
                names = ", ".join(sorted(available))
                raise ValueError(
                    f"Unknown source_type {source_type!r}. Use one of: {names}, auto."
                ) from exc
            if not candidates[0].supports(reference):
                raise ValueError(
                    f"The {source_type!r} strategy does not recognize {reference!r}. "
                    "Use source_type='auto' to try every supported strategy."
                )
        applicable = [item for item in candidates if item.supports(reference)]
        if not applicable:
            raise SourceResolutionError(reference, [])

        attempts: list[tuple[str, str]] = []
        for adapter in applicable:
            try:
                candidate = await adapter.acquire(reference)
            except (OSError, ValueError) as exc:
                attempts.append((adapter.name, str(exc)))
                continue
            try:
                return await asyncio.to_thread(
                    self.installer.install,
                    candidate.directory,
                    name=name,
                    overwrite=overwrite,
                    source_label=reference,
                    strategy=adapter.name,
                )
            finally:
                candidate.cleanup()
        raise SourceResolutionError(reference, attempts)

    async def remove(self, name: str) -> bool:
        return await asyncio.to_thread(self.installer.remove, name)


__all__ = ["SkillManager"]
