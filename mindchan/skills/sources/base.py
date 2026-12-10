"""Source-resolution contract for skill acquisition.

The installer only ever sees a staged directory. Individual adapters are
responsible for turning a user reference into that directory, which keeps
GitHub, HTTP, archive, and local concerns out of installation.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

from ..archive import SourceError


@dataclass
class SkillCandidate:
    """A staged skill source that the installer can validate and copy."""

    directory: Path
    source: str
    strategy: str
    _temporary_root: Path | None = field(default=None, repr=False)

    def cleanup(self) -> None:
        if self._temporary_root is not None:
            shutil.rmtree(self._temporary_root, ignore_errors=True)
            self._temporary_root = None

    def __enter__(self) -> "SkillCandidate":
        return self

    def __exit__(self, *_exc_info: object) -> None:
        self.cleanup()


@runtime_checkable
class SkillSource(Protocol):
    name: str

    def supports(self, reference: str) -> bool: ...

    async def acquire(self, reference: str) -> SkillCandidate: ...


class SourceResolutionError(ValueError):
    """Raised when no supported source adapter could acquire the reference."""

    def __init__(self, reference: str, attempts: list[tuple[str, str]]) -> None:
        self.reference = reference
        self.attempts = attempts
        detail = "; ".join(f"{name}: {error}" for name, error in attempts)
        super().__init__(
            f"Could not acquire a skill from {reference!r}. "
            f"Supported strategies that were tried: {detail or 'none'}. "
            "Provide a local skill directory, an HTTPS SKILL.md or archive URL, "
            "a GitHub repository/tree URL, or a Git repository URL."
        )


def describe_sources(sources: list[SkillSource], reference: str) -> list[dict]:
    """Return which strategies claim a reference, for agent diagnostics."""

    return [
        {"strategy": source.name, "supports": source.supports(reference)}
        for source in sources
    ]


__all__ = [
    "SkillCandidate",
    "SkillSource",
    "SourceError",
    "SourceResolutionError",
    "describe_sources",
]
